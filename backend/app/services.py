import json
import time
import asyncio
from threading import Lock
from datetime import timedelta
from math import isfinite
import httpx
from pydantic import BaseModel, Field, field_validator
from .core.config import settings

_geocode_cache: dict[str, tuple[float, dict | None]] = {}
_geocode_lock = Lock()
_location_search_cache: dict[str, tuple[float, list[dict]]] = {}
_location_search_lock = Lock()
_nominatim_last_request = 0.0
_nominatim_async_lock = asyncio.Lock()
_route_cache: dict[str, tuple[float, dict | None]] = {}

class ItineraryDay(BaseModel):
    day: int = Field(ge=1)
    date: str
    morning: str = Field(min_length=3)
    afternoon: str = Field(min_length=3)
    evening: str = Field(min_length=3)
    transport: str = Field(min_length=3)
    estimated_cost: float = Field(ge=0)
    section: str = 'sightseeing'
    journey: dict | None = None

    @field_validator('estimated_cost')
    @classmethod
    def estimate_is_finite(cls, value: float) -> float:
        if not isfinite(value):
            raise ValueError('Daily estimate must be finite')
        return value

def _journey_timeline(trip):
    moving=bool((trip.origin or '').strip()) and trip.origin.strip().casefold()!=trip.destination.strip().casefold()
    outbound_hours=getattr(trip,'outbound_duration_hours',None)
    return_hours=getattr(trip,'return_duration_hours',None)
    outbound_km=getattr(trip,'outbound_distance_km',None)
    return_km=getattr(trip,'return_distance_km',None)
    transport=(getattr(trip,'transport_preference','Other') or 'Other').strip()
    arrival_offset=max(1,int((outbound_hours+23.999999)//24)) if outbound_hours else 1
    arrival_date=trip.start_date+timedelta(days=arrival_offset)
    result=[]
    day_count=(trip.end_date-trip.start_date).days+1
    for index in range(day_count):
        current=trip.start_date+timedelta(days=index)
        row={'day':index+1,'date':str(current),'section':'sightseeing','journey':None}
        if not moving:
            result.append(row); continue
        outbound={'origin':trip.origin,'destination':trip.destination,'travel_date':str(trip.start_date),'transportation':transport,'estimated_duration_hours':outbound_hours,'estimated_distance_km':outbound_km,'estimate_source':'OSRM driving route estimate' if outbound_km and transport.casefold() in {'car','rental car'} else ('user-provided estimate' if outbound_hours else 'duration not provided')}
        returning={'origin':trip.destination,'destination':trip.origin,'travel_date':str(trip.end_date),'transportation':transport,'estimated_duration_hours':return_hours,'estimated_distance_km':return_km,'estimate_source':'OSRM driving route estimate' if return_km and transport.casefold() in {'car','rental car'} else ('user-provided estimate' if return_hours else 'duration not provided')}
        if trip.start_date==trip.end_date:
            row.update(section='journey_conflict',journey={'outbound':outbound,'return':returning},morning='The selected dates leave no destination stay: outbound and return travel are both set for this date. Choose a longer trip window.')
        elif current==trip.start_date:
            row.update(section='outbound_journey',journey=outbound,morning=f'Travel from {trip.origin} to {trip.destination}. '+(f'Estimated journey time: {outbound_hours:g} hours. ' if outbound_hours else 'Journey duration is unconfirmed; enter a realistic estimate before relying on the sightseeing schedule. ')+(f'Estimated route distance: {outbound_km:g} km.' if outbound_km else 'No verified route distance is available.'),afternoon='Continue the outbound journey and allow for check-in and local transfer time.',evening='Arrival timing is unknown; rest and keep plans flexible. No scheduled sightseeing.',transport=f'{transport} - outbound journey')
        elif current==trip.end_date:
            if arrival_date>=trip.end_date:
                row.update(section='journey_conflict',journey={'outbound':outbound,'return':returning},morning=f'The outbound arrival estimate ({arrival_date}) is on or after the return date ({trip.end_date}). The destination stay does not fit these dates; revise dates or travel estimates.')
            else:
                row.update(section='return_journey',journey=returning,morning=f'Return travel from {trip.destination} to {trip.origin}. '+(f'Estimated journey time: {return_hours:g} hours. ' if return_hours else 'Return journey duration is unconfirmed; check the selected operator or provide an estimate. ')+(f'Estimated route distance: {return_km:g} km.' if return_km else 'No verified route distance is available.'),afternoon='Continue the return journey. Do not schedule destination activities today.',evening='Arrive at the origin according to the confirmed travel arrangement; no schedule or availability is assumed.',transport=f'{transport} - return journey')
        elif current<arrival_date:
            row.update(section='outbound_journey',journey=outbound,morning=f'Continue the outbound journey from {trip.origin} to {trip.destination}.',afternoon='Travel day; no sightseeing is scheduled.',evening='Continue travel or rest according to the confirmed transport arrangement.',transport=f'{transport} - outbound journey')
        elif current==arrival_date:
            row.update(section='destination_arrival',journey=outbound,morning=f'Arrive in {trip.destination} (estimated arrival date from the provided journey duration). Check in and allow time for local transfers.',afternoon='Keep plans light and flexible; sightseeing depends on actual arrival and check-in time.',evening='Rest or take a nearby walk only if arrival time and conditions allow.',transport='Arrival and local transfer')
        else:
            row['section']='sightseeing'
        result.append(row)
    return result

def _apply_fixed_journey_days(schedule,rows):
    for index,day in enumerate(schedule):
        rows[index]['section']=day['section']
        rows[index]['journey']=day.get('journey')
        for key in ('morning','afternoon','evening','transport'):
            if key in day: rows[index][key]=day[key]
    return rows

def make_itinerary(trip):
    days=(trip.end_date-trip.start_date).days+1
    schedule=_journey_timeline(trip)
    if settings.openai_api_key:
        try:
            from openai import OpenAI
            client=OpenAI(api_key=settings.openai_api_key,timeout=25)
            response=client.chat.completions.create(model=settings.openai_model,response_format={'type':'json_object'},messages=[
                {'role':'system','content':'Return JSON with key days: array. Each item has day,date,morning,afternoon,evening,transport,estimated_cost. Respect the supplied date-by-date journey timeline exactly: do not place sightseeing on outbound, continuing-travel, arrival, return or conflict days. Sightseeing is allowed only on dates marked sightseeing. Include both transport legs, accommodation, food, local transport and activities within the total trip budget target. Label any cost split as estimates; never imply live prices, fares, schedules or availability.'},
                {'role':'user','content':f'Plan the complete trip for {trip.origin or "unspecified origin"} to {trip.destination}, departure {trip.start_date}, return travel date {trip.end_date}; travelers {trip.travelers}; travel style {trip.travel_type}; total budget target {trip.budget}; interests {trip.preferences}; transport {trip.transport_preference}; accommodation {trip.accommodation_preference}. Outbound estimate hours={getattr(trip,"outbound_duration_hours",None)}, distance km={getattr(trip,"outbound_distance_km",None)}; return estimate hours={getattr(trip,"return_duration_hours",None)}, distance km={getattr(trip,"return_distance_km",None)}. These are estimates, not confirmed prices or schedules. Fixed timeline: {json.dumps(schedule)}. Fill useful destination activities only for sightseeing rows, and return one row per date.'}])
            data=json.loads(response.choices[0].message.content)
            rows=data.get('days') if isinstance(data,dict) else None
            if isinstance(rows,list) and len(rows)==days:
                validated=[ItineraryDay.model_validate(row) for row in rows]
                if all(row.day==index and row.date==schedule[index-1]['date'] for index,row in enumerate(validated,1)):
                    return _apply_fixed_journey_days(schedule,[row.model_dump() for row in validated])
        except Exception:
            pass
    rows=[]
    for index,day in enumerate(schedule):
        rows.append({'day':index+1,'date':day['date'],'section':day['section'],'journey':day.get('journey'),'morning':day.get('morning',f'Explore a central area of {trip.destination}; check opening times before visiting.'),'afternoon':day.get('afternoon','Choose a nearby museum, viewpoint or cultural site based on your interests.'),'evening':day.get('evening','Try a locally recommended dinner spot and take an easy evening walk.'),'transport':day.get('transport','Prefer walking and local public transit; confirm routes on the day.'),'estimated_cost':round(trip.budget/max(days,1))})
    return _apply_fixed_journey_days(schedule,rows)

def chat_reply(messages: list[dict[str, str]], trip_context: str = '') -> str:
    if settings.openai_api_key:
        try:
            from openai import OpenAI
            response = OpenAI(api_key=settings.openai_api_key, timeout=20).chat.completions.create(
                model=settings.openai_model,
                messages=[{'role': 'system', 'content': f'You are SmartTrip, a practical travel planner. Use the conversation context and the traveler data below when useful. Never claim live prices, availability, current conditions or confirmed bookings. Label estimates and ask for missing trip details. Traveler saved trips: {trip_context or "none"}.'}, *messages[-20:]],
            )
            answer = response.choices[0].message.content
            if answer and answer.strip():
                return answer.strip()
        except Exception:
            pass
    last = messages[-1]['content'] if messages else 'your trip'
    return f'I can help you plan around “{last[:120]}”. I don’t have live booking or conditions data, so confirm opening hours, transport and weather near your travel date. Share your dates, starting city and budget for more tailored suggestions.'

async def _nominatim_search(params: dict, timeout: float = 10):
    global _nominatim_last_request
    async with _nominatim_async_lock:
        delay=1.0-(time.monotonic()-_nominatim_last_request)
        if delay>0: await asyncio.sleep(delay)
        async with httpx.AsyncClient(timeout=timeout,headers={'User-Agent':'SmartTripAI/1.0 (travel planning application)'}) as client:
            response=await client.get('https://nominatim.openstreetmap.org/search',params=params)
            response.raise_for_status()
            rows=response.json()
        _nominatim_last_request=time.monotonic()
        return rows

async def geocode(place: str):
    key=place.strip().casefold()
    with _geocode_lock:
        cached=_geocode_cache.get(key)
        if cached and time.monotonic()-cached[0]<3600: return cached[1]
    rows=await _nominatim_search({'q':place,'format':'jsonv2','limit':1},timeout=8)
    location={'name':rows[0]['display_name'],'latitude':float(rows[0]['lat']),'longitude':float(rows[0]['lon'])} if rows else None
    with _geocode_lock: _geocode_cache[key]=(time.monotonic(),location)
    return location

async def search_locations(query: str):
    key=query.strip().casefold()
    if len(key)<2: return []
    with _location_search_lock:
        cached=_location_search_cache.get(key)
        if cached and time.monotonic()-cached[0]<3600: return cached[1]
    rows=await _nominatim_search({'q':query.strip(),'format':'jsonv2','addressdetails':1,'limit':8})
    results=[]
    for row in rows:
        address=row.get('address') or {}
        name=(address.get('city') or address.get('town') or address.get('village') or address.get('municipality') or address.get('county') or row.get('name') or row.get('display_name','').split(',')[0]).strip()
        country=address.get('country','')
        region=address.get('state') or address.get('region') or address.get('county','')
        if not name or not row.get('lat') or not row.get('lon'): continue
        results.append({'name':name,'region':region,'country':country,'display_name':row.get('display_name',name),'latitude':float(row['lat']),'longitude':float(row['lon']),'type':row.get('type'),'image':None})
    with _location_search_lock: _location_search_cache[key]=(time.monotonic(),results)
    return results

async def _osrm_leg(origin: dict, destination: dict):
    coordinates=f"{origin['longitude']},{origin['latitude']};{destination['longitude']},{destination['latitude']}"
    async with httpx.AsyncClient(timeout=12,headers={'User-Agent':'SmartTripAI/1.0 (travel planning application)'}) as client:
        response=await client.get(f'https://router.project-osrm.org/route/v1/driving/{coordinates}',params={'overview':'false','steps':'false'})
        response.raise_for_status()
        data=response.json()
    routes=data.get('routes') or []
    if data.get('code')!='Ok' or not routes: return None
    route=routes[0]
    return {'duration_hours':round(float(route['duration'])/3600,1),'distance_km':round(float(route['distance'])/1000,1)}

async def road_route_estimate(origin_name: str, destination_name: str):
    key=f'{origin_name.strip().casefold()}|{destination_name.strip().casefold()}'
    cached=_route_cache.get(key)
    if cached and time.monotonic()-cached[0]<21600: return cached[1]
    origin=await geocode(origin_name)
    destination=await geocode(destination_name)
    if not origin or not destination: return None
    outbound=await _osrm_leg(origin,destination)
    returning=await _osrm_leg(destination,origin)
    if not outbound or not returning: return None
    result={'origin':origin,'destination':destination,'outbound':outbound,'return':returning,'provider':'OSRM driving route estimate','note':'Road-network estimate only; does not include departure time, traffic, stops, weather, or current road restrictions.'}
    _route_cache[key]=(time.monotonic(),result)
    return result

async def weather(place: str, latitude: float | None = None, longitude: float | None = None):
    location = {'name':place,'latitude':latitude,'longitude':longitude} if latitude is not None and longitude is not None else await geocode(place)
    if not location: return {'location':place,'available':False,'message':'Location could not be found.'}
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get('https://api.open-meteo.com/v1/forecast',params={'latitude':location['latitude'],'longitude':location['longitude'],'current':'temperature_2m,precipitation,weather_code','daily':'temperature_2m_max,temperature_2m_min,precipitation_probability_max','forecast_days':5,'timezone':'auto'}); r.raise_for_status()
    return {'location':location,'forecast':r.json(),'available':True}
