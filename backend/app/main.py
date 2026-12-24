import json
from datetime import datetime, timedelta
from collections import defaultdict, deque
from threading import Lock
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import func
from .database import get_db
from .models import User, Trip, Expense, ChatSession, ChatMessage
from .schemas import Register, Login, TripCreate, ExpenseCreate, ChatIn, ProfileUpdate, ItineraryUpdate
from .security import hash_password, verify_password, create_token, token_user
from .services import make_itinerary, weather, chat_reply, geocode, search_locations, road_route_estimate
from .core.config import settings

app = FastAPI(title='SmartTrip AI', version='1.0.0', description='Travel planning, weather and saved trips.')
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=['*'], allow_headers=['*'])
bearer = HTTPBearer(auto_error=False)
_requests = defaultdict(deque)
_request_lock = Lock()

@app.middleware('http')
async def rate_limit(request: Request, call_next):
    if request.url.path.startswith('/api/') and request.url.path != '/api/health':
        client = request.client.host if request.client else 'unknown'
        now = datetime.utcnow()
        with _request_lock:
            bucket = _requests[client]
            while bucket and now - bucket[0] > timedelta(minutes=1): bucket.popleft()
            if len(bucket) >= settings.rate_limit_per_minute:
                from fastapi.responses import JSONResponse
                return JSONResponse({'detail': 'Too many requests. Please wait a moment and try again.'}, status_code=429)
            bucket.append(now)
    return await call_next(request)
def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if not creds: raise HTTPException(401, 'Sign in to continue')
    try: uid = token_user(creds.credentials)
    except ValueError: raise HTTPException(401, 'Session expired. Please sign in again.')
    user = db.get(User, uid)
    if not user: raise HTTPException(401, 'Account not found')
    return user
def trip_dict(t):
    return {'id':t.id,'title':t.title,'origin':t.origin,'destination':t.destination,'start_date':str(t.start_date),'end_date':str(t.end_date),'travelers':t.travelers,'budget':t.budget,'travel_type':t.travel_type,'preferences':t.preferences,'transport_preference':t.transport_preference,'accommodation_preference':t.accommodation_preference,'outbound_duration_hours':t.outbound_duration_hours,'return_duration_hours':t.return_duration_hours,'outbound_distance_km':t.outbound_distance_km,'return_distance_km':t.return_distance_km,'itinerary':json.loads(t.itinerary or '[]'),'created_at':t.created_at.isoformat()}

@app.get('/api/health')
def health(): return {'status':'ok','service':'SmartTrip AI'}
@app.post('/api/auth/register')
def register(data: Register, db: Session = Depends(get_db)):
    if db.query(User).filter(func.lower(User.email)==data.email.lower()).first(): raise HTTPException(409,'An account with this email already exists')
    user=User(name=data.name.strip(),email=data.email.lower(),password_hash=hash_password(data.password)); db.add(user); db.commit(); db.refresh(user)
    return {'token':create_token(user.id),'user':{'id':user.id,'name':user.name,'email':user.email}}
@app.post('/api/auth/login')
def login(data: Login, db: Session = Depends(get_db)):
    user=db.query(User).filter(func.lower(User.email)==data.email.lower()).first()
    if not user or not verify_password(data.password,user.password_hash): raise HTTPException(401,'Email or password is incorrect')
    return {'token':create_token(user.id),'user':{'id':user.id,'name':user.name,'email':user.email}}
@app.get('/api/auth/me')
def me(user: User = Depends(current_user)): return {'id':user.id,'name':user.name,'email':user.email}
@app.patch('/api/auth/me')
def update_me(data:ProfileUpdate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    user.name=data.name; db.commit(); db.refresh(user); return {'id':user.id,'name':user.name,'email':user.email}
@app.get('/api/trips')
def list_trips(user: User=Depends(current_user),db:Session=Depends(get_db)): return [trip_dict(t) for t in db.query(Trip).filter_by(user_id=user.id).order_by(Trip.created_at.desc()).all()]
@app.post('/api/trips')
def create_trip(data:TripCreate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    trip=Trip(**data.model_dump(),user_id=user.id); db.add(trip); db.commit(); db.refresh(trip); trip.itinerary=json.dumps(make_itinerary(trip)); db.commit(); db.refresh(trip); return trip_dict(trip)
@app.get('/api/routes/estimate')
async def estimate_route(origin:str,destination:str,transport:str='Car'):
    if transport.strip().casefold() not in {'car','rental car'}:
        raise HTTPException(422,'Reliable automatic duration is available only for a road route. Enter the outbound and return travel durations for this transport mode.')
    if not origin.strip() or not destination.strip(): raise HTTPException(422,'Enter an origin and destination first.')
    try:
        estimate=await road_route_estimate(origin,destination)
        if not estimate: raise HTTPException(404,'A road route could not be estimated. Enter your own journey duration instead.')
        return estimate
    except HTTPException: raise
    except Exception: raise HTTPException(502,'Road route estimation is temporarily unavailable. Enter your own journey duration instead.')
@app.get('/api/trips/{trip_id}')
def get_trip(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    return trip_dict(t)
@app.put('/api/trips/{trip_id}')
def update_trip(trip_id:int,data:TripCreate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    values=data.model_dump()
    itinerary_inputs={'origin','destination','start_date','end_date','travelers','budget','preferences','transport_preference','accommodation_preference','outbound_duration_hours','return_duration_hours','outbound_distance_km','return_distance_km'}
    rebuild=any(getattr(t,key)!=values[key] for key in itinerary_inputs)
    for k,v in values.items(): setattr(t,k,v)
    if rebuild: t.itinerary=json.dumps(make_itinerary(t))
    db.commit(); db.refresh(t); return trip_dict(t)
@app.delete('/api/trips/{trip_id}',status_code=204)
def delete_trip(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    db.delete(t); db.commit()
@app.post('/api/trips/{trip_id}/duplicate')
def duplicate_trip(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    original=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not original: raise HTTPException(404,'Trip not found')
    copy=Trip(user_id=user.id,title=f'{original.title[:173]} (copy)',origin=original.origin,destination=original.destination,start_date=original.start_date,end_date=original.end_date,travelers=original.travelers,budget=original.budget,travel_type=original.travel_type,preferences=original.preferences,transport_preference=original.transport_preference,accommodation_preference=original.accommodation_preference,outbound_duration_hours=original.outbound_duration_hours,return_duration_hours=original.return_duration_hours,outbound_distance_km=original.outbound_distance_km,return_distance_km=original.return_distance_km,itinerary=original.itinerary)
    db.add(copy); db.commit(); db.refresh(copy); return trip_dict(copy)
@app.post('/api/trips/{trip_id}/regenerate')
def regenerate(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    t.itinerary=json.dumps(make_itinerary(t)); db.commit(); return trip_dict(t)
@app.put('/api/trips/{trip_id}/itinerary')
def update_itinerary(trip_id:int,data:ItineraryUpdate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    expected=(t.end_date-t.start_date).days+1
    if len(data.days)!=expected: raise HTTPException(422,f'Itinerary must contain exactly {expected} days')
    if any(day.day!=index for index,day in enumerate(data.days,1)): raise HTTPException(422,'Itinerary day numbers must be sequential')
    t.itinerary=json.dumps([day.model_dump(mode='json') for day in data.days]); db.commit(); db.refresh(t); return trip_dict(t)
@app.post('/api/trips/{trip_id}/expenses')
def add_expense(trip_id:int,data:ExpenseCreate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    item=Expense(trip_id=t.id,**data.model_dump()); db.add(item); db.commit(); db.refresh(item); return {'id':item.id,'category':item.category,'label':item.label,'amount':item.amount,'spent_on':str(item.spent_on)}
@app.get('/api/trips/{trip_id}/expenses')
def expenses(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    if not t: raise HTTPException(404,'Trip not found')
    rows=db.query(Expense).filter_by(trip_id=t.id).all(); by_day={str(day):sum(x.amount for x in rows if str(x.spent_on)==str(day)) for day in sorted({x.spent_on for x in rows})}; return {'items':[{'id':x.id,'category':x.category,'label':x.label,'amount':x.amount,'spent_on':str(x.spent_on)} for x in rows],'total':sum(x.amount for x in rows),'by_category':{c:sum(x.amount for x in rows if x.category==c) for c in set(x.category for x in rows)},'by_day':by_day}
@app.delete('/api/trips/{trip_id}/expenses/{expense_id}',status_code=204)
def delete_expense(trip_id:int,expense_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    trip=db.query(Trip).filter_by(id=trip_id,user_id=user.id).first()
    item=db.query(Expense).filter_by(id=expense_id,trip_id=trip_id).first() if trip else None
    if not item: raise HTTPException(404,'Expense not found')
    db.delete(item); db.commit()
@app.get('/api/weather')
async def get_weather(place:str):
    try:return await weather(place)
    except Exception: return {'location':place,'available':False,'message':'Weather is temporarily unavailable. Please try again later.'}
@app.get('/api/geocode')
async def get_geocode(place:str):
    try:
        location=await geocode(place)
        return {'available':bool(location),'location':location,'message':None if location else 'Location could not be found.'}
    except Exception:
        return {'available':False,'location':None,'message':'Location lookup is temporarily unavailable.'}
@app.get('/api/locations/search')
async def search_global_locations(q:str):
    if len(q.strip())<2: return {'results':[],'attribution':'© OpenStreetMap contributors'}
    try:
        return {'results':await search_locations(q),'attribution':'© OpenStreetMap contributors'}
    except Exception:
        raise HTTPException(502,'Global location search is temporarily unavailable. Please try again.')
@app.get('/api/locations/details')
async def location_details(name:str,latitude:float,longitude:float):
    try:
        return await weather(name,latitude,longitude)
    except Exception:
        return {'location':{'name':name,'latitude':latitude,'longitude':longitude},'available':False,'message':'Weather information is temporarily unavailable.'}
@app.get('/api/destinations')
def destinations(q:str=''):
    q=q.strip().casefold()
    catalog=[
        {'name':'Manali','country':'India','description':'A Himalayan town for mountain scenery, cafes and outdoor excursions.','best_time':'March–June, October–February','budget':'₹1,500–₹4,000 / day','image':'photo-1626621341517-bbf3d9990a23','attractions':['Hidimba Devi Temple','Old Manali','Solang Valley','Rohtang Pass (seasonal; verify access and permits)'],'recommendations':['Allow extra travel time on mountain roads.','Check weather and local access rules before outdoor excursions.','Keep one flexible day for changing mountain conditions.']},
        {'name':'Jaipur','country':'India','description':'A historic city known for palaces, markets and Rajasthani food.','best_time':'October–March','budget':'₹1,200–₹3,500 / day','image':'photo-1599661046827-dacff0c0f09a','attractions':['Amber Fort','Hawa Mahal','City Palace','Jantar Mantar'],'recommendations':['Group nearby Old City sights to reduce cross-town travel.','Plan outdoor sightseeing for cooler morning hours.','Check each site’s current opening hours before visiting.']},
        {'name':'Varkala','country':'India','description':'Coastal cliffs, beaches and a relaxed cafe culture.','best_time':'October–March','budget':'₹1,500–₹4,000 / day','image':'photo-1602216056096-3b40cc0c9944','attractions':['Varkala Cliff','Papanasam Beach','Janardanaswamy Temple','Kappil Beach'],'recommendations':['Follow local beach and cliff safety guidance.','Keep beach visits flexible around sea and weather conditions.','Try local cafes while checking current hours in person.']},
        {'name':'Rishikesh','country':'India','description':'Riverfront temples, yoga and adventure activities in the foothills.','best_time':'September–April','budget':'₹1,000–₹3,000 / day','image':'photo-1718528565878-7fd7c72f5196','attractions':['Triveni Ghat','Ram Jhula','Lakshman Jhula area','Neer Garh Waterfall'],'recommendations':['Use licensed operators for adventure activities.','Follow posted river safety guidance and local restrictions.','Allow time for traffic around the bridges and riverfront.']},
        {'name':'Udaipur','country':'India','description':'Lakeside architecture, old town streets and local crafts.','best_time':'October–March','budget':'₹1,500–₹4,000 / day','image':'photo-1695956353120-54ce5e91632b','attractions':['City Palace','Lake Pichola','Jagdish Temple','Saheliyon-ki-Bari'],'recommendations':['Explore the old city on foot where practical.','Check boat service conditions locally before planning around them.','Leave time for lakeside walks around sunset.']},
        {'name':'Delhi','country':'India','description':'India’s capital blends historic monuments, lively markets and a broad food scene.','best_time':'October–March','budget':'₹1,500–₹4,500 / day','image':'photo-1587474260584-136574528ed5','attractions':['Red Fort','Humayun’s Tomb','Qutub Minar','India Gate'],'recommendations':['Group nearby sights and account for city traffic.','Use public transit where it suits your route.','Check monument hours and air quality close to your visit.']},
        {'name':'Mumbai','country':'India','description':'A coastal city known for historic architecture, arts, markets and diverse food.','best_time':'November–February','budget':'₹2,000–₹5,000 / day','image':'photo-1570168007204-dfb528c6958f','attractions':['Gateway of India','Chhatrapati Shivaji Maharaj Terminus','Marine Drive','Sanjay Gandhi National Park'],'recommendations':['Plan around traffic and monsoon conditions.','Use local rail or metro only when routes and timing suit your plans.','Check ferry and park operations locally before setting out.']},
        {'name':'Goa','country':'India','description':'A coastal region with beaches, heritage sites and a varied food culture.','best_time':'November–February','budget':'₹2,000–₹6,000 / day','image':'photo-1512343879784-a960bf40e7f2','attractions':['Old Goa churches','Fontainhas','Palolem Beach','Dudhsagar Falls (seasonal access)'],'recommendations':['Choose a base near the areas you plan to explore.','Check beach safety flags and monsoon travel conditions.','Use licensed local transport and activity providers.']},
        {'name':'Shimla','country':'India','description':'A hill station with colonial-era streets, mountain views and nearby nature walks.','best_time':'March–June, October–December','budget':'₹1,500–₹4,000 / day','image':'photo-1597074866923-dc0589150358','attractions':['The Ridge','Mall Road','Jakhoo Temple','Kufri'],'recommendations':['Expect slower road travel in busy seasons.','Pack layers because mountain weather can shift.','Check road and attraction access before day trips.']},
        {'name':'Srinagar','country':'India','description':'A lakeside city with gardens, mountain scenery and Kashmiri crafts and cuisine.','best_time':'April–October','budget':'₹2,000–₹6,000 / day','image':'photo-1595815771614-ade9d652a65d','attractions':['Dal Lake','Mughal gardens','Hazratbal Shrine','Old Srinagar'],'recommendations':['Check current local travel advisories and access conditions.','Confirm shikara and garden operations locally.','Plan with flexible timing for changing mountain weather.']},
        {'name':'Agra','country':'India','description':'A historic city and home to the Taj Mahal and other Mughal-era landmarks.','best_time':'October–March','budget':'₹1,500–₹4,000 / day','image':'photo-1564507592333-c60657eea523','attractions':['Taj Mahal','Agra Fort','Mehtab Bagh','Itmad-ud-Daulah'],'recommendations':['Check monument entry hours and ticket rules before travel.','Visit outdoor landmarks earlier in the day when practical.','Allow time for traffic between sites.']},
        {'name':'Varanasi','country':'India','description':'A historic river city known for its ghats, temples, crafts and cuisine.','best_time':'October–March','budget':'₹1,200–₹3,500 / day','image':'photo-1561361513-2d000a50f0dc','attractions':['Dashashwamedh Ghat','Assi Ghat','Kashi Vishwanath Temple','Sarnath'],'recommendations':['Respect local customs at religious sites.','Use licensed guides and boat operators.','Check access and timing locally, especially around ceremonies.']},
        {'name':'Kochi','country':'India','description':'A port city with a historic waterfront, arts scene and Kerala cuisine.','best_time':'October–March','budget':'₹1,500–₹4,000 / day','image':'photo-1602216056096-3b40cc0c9944','attractions':['Fort Kochi','Mattancherry Palace','Jew Town','Kerala Folklore Museum'],'recommendations':['Use ferries where convenient and check current schedules.','Keep outdoor plans flexible during the monsoon.','Explore local food and heritage areas at an unhurried pace.']},
        {'name':'Bengaluru','country':'India','description':'A modern city with gardens, museums, neighbourhood cafes and a growing arts scene.','best_time':'October–February','budget':'₹1,800–₹5,000 / day','image':'photo-1596176530529-78163a4f7af2','attractions':['Lalbagh Botanical Garden','Cubbon Park','Bengaluru Palace','National Gallery of Modern Art'],'recommendations':['Allow generous time for cross-city traffic.','Plan garden visits in the cooler parts of the day.','Check museum schedules before visiting.']},
        {'name':'Amritsar','country':'India','description':'A Punjabi city known for Sikh heritage, markets and regional food.','best_time':'October–March','budget':'₹1,200–₹3,500 / day','image':'photo-1627894483216-2138af692e32','attractions':['Golden Temple','Jallianwala Bagh','Partition Museum','Gobindgarh Fort'],'recommendations':['Follow visitor guidance and dress respectfully at religious sites.','Check museum hours and event schedules.','Try local food while considering dietary needs.']}
    ]
    return [x for x in catalog if q in (x['name']+' '+x['country']).casefold()]
@app.get('/api/chat/sessions')
def chat_sessions(user:User=Depends(current_user),db:Session=Depends(get_db)):
    sessions=db.query(ChatSession).filter_by(user_id=user.id).order_by(ChatSession.id.desc()).all()
    return [{'id':s.id,'title':s.title,'messages':[{'role':m.role,'content':m.content,'created_at':m.created_at.isoformat()} for m in s.messages]} for s in sessions]
@app.delete('/api/chat/sessions/{session_id}',status_code=204)
def delete_chat_session(session_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    session=db.query(ChatSession).filter_by(id=session_id,user_id=user.id).first()
    if not session: raise HTTPException(404,'Chat session not found')
    db.delete(session); db.commit()
@app.post('/api/chat')
def chat(data:ChatIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    session=db.query(ChatSession).filter_by(id=data.session_id,user_id=user.id).first() if data.session_id else None
    if data.session_id and not session: raise HTTPException(404,'Chat session not found')
    if not session:
        session=ChatSession(user_id=user.id,title=data.message[:80]); db.add(session); db.commit(); db.refresh(session)
    history=[{'role':m.role,'content':m.content} for m in session.messages]
    history.append({'role':'user','content':data.message})
    saved=db.query(Trip).filter_by(user_id=user.id).order_by(Trip.created_at.desc()).limit(5).all()
    trip_context='; '.join(f'{trip.title}: {trip.origin} to {trip.destination}, {trip.start_date}–{trip.end_date}, estimated budget {trip.budget}' for trip in saved)
    reply=chat_reply(history,trip_context)
    db.add_all([ChatMessage(session_id=session.id,role='user',content=data.message),ChatMessage(session_id=session.id,role='assistant',content=reply)])
    db.commit()
    return {'session_id':session.id,'reply':reply}
