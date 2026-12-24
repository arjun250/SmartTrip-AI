import app.main as main

def trip_payload(**changes):
    return {'title':'Manali escape','origin':'Delhi','destination':'Manali','start_date':'2027-01-10','end_date':'2027-01-13','travelers':2,'budget':25000,'travel_type':'couple','preferences':'nature, food',**changes}

def test_auth_and_trip_crud(client,account):
    assert client.get('/api/auth/me',headers=account).json()['email']=='traveler@example.com'
    created=client.post('/api/trips',headers=account,json=trip_payload())
    assert created.status_code==200
    trip=created.json()
    assert len(trip['itinerary'])==4
    assert client.get(f"/api/trips/{trip['id']}",headers=account).status_code==200
    updated=client.put(f"/api/trips/{trip['id']}",headers=account,json=trip_payload(title='Updated escape'))
    assert updated.json()['title']=='Updated escape'
    duplicate=client.post(f"/api/trips/{trip['id']}/duplicate",headers=account)
    assert duplicate.status_code==200 and duplicate.json()['title']=='Updated escape (copy)'
    assert client.delete(f"/api/trips/{trip['id']}",headers=account).status_code==204
    assert client.get(f"/api/trips/{trip['id']}",headers=account).status_code==404

def test_trip_validation_and_ownership(client,account):
    invalid=client.post('/api/trips',headers=account,json=trip_payload(end_date='2027-03-15'))
    assert invalid.status_code==422
    created=client.post('/api/trips',headers=account,json=trip_payload()).json()
    other=client.post('/api/auth/register',json={'name':'Other user','email':'other@example.com','password':'another-secure-password'}).json()
    headers={'Authorization':f"Bearer {other['token']}"}
    assert client.get(f"/api/trips/{created['id']}",headers=headers).status_code==404

def test_expense_validation_and_summary(client,account):
    trip=client.post('/api/trips',headers=account,json=trip_payload()).json()
    path=f"/api/trips/{trip['id']}/expenses"
    assert client.post(path,headers=account,json={'category':'food','label':'Lunch','amount':850,'spent_on':'2027-01-11'}).status_code==200
    assert client.post(path,headers=account,json={'category':'food','label':'Bad','amount':'NaN'}).status_code==422
    summary=client.get(path,headers=account).json()
    assert summary['total']==850 and summary['by_category']['Food']==850 and summary['by_day']['2027-01-11']==850

def test_chat_history_is_saved(client,account):
    first=client.post('/api/chat',headers=account,json={'message':'Plan a quiet trip'}).json()
    second=client.post('/api/chat',headers=account,json={'message':'My budget is 20000','session_id':first['session_id']}).json()
    assert second['session_id']==first['session_id']
    sessions=client.get('/api/chat/sessions',headers=account).json()
    assert len(sessions)==1 and len(sessions[0]['messages'])==4

def test_weather_route_uses_mocked_forecast(client,monkeypatch):
    async def fake_weather(place):
        return {'location':place,'available':True,'forecast':{'current':{'temperature_2m':18}}}
    monkeypatch.setattr(main,'weather',fake_weather)
    response=client.get('/api/weather?place=Manali')
    assert response.status_code==200 and response.json()['forecast']['current']['temperature_2m']==18

def test_destination_search_keeps_existing_results_and_detail_fields(client):
    response=client.get('/api/destinations')
    assert response.status_code==200
    all_destinations=response.json()
    original_destinations={'Manali','Jaipur','Varkala','Rishikesh','Udaipur'}
    destination_names={item['name'] for item in all_destinations}
    assert original_destinations<=destination_names
    assert len(destination_names)==len(all_destinations)
    for item in all_destinations:
        assert item['name']
        assert item['country']
        assert item['image']
        assert item['description']
        assert item['best_time']
        assert item['budget']
        assert item['attractions']
        assert item['recommendations']
    manali=next(item for item in all_destinations if item['name']=='Manali')
    assert 'Hidimba Devi Temple' in manali['attractions'] and manali['recommendations']
    filtered=client.get('/api/destinations?q=Jaipur').json()
    assert [item['name'] for item in filtered]==['Jaipur']

def test_itinerary_can_be_edited(client,account):
    trip=client.post('/api/trips',headers=account,json=trip_payload()).json()
    days=trip['itinerary']
    days[0]['morning']='Walk through the old town after checking local hours.'
    response=client.put(f"/api/trips/{trip['id']}/itinerary",headers=account,json={'days':days})
    assert response.status_code==200
    assert response.json()['itinerary'][0]['morning'].startswith('Walk through')

def test_registration_and_protected_route(client):
    assert client.get('/api/trips').status_code==401
    payload={'name':'Traveler','email':'same@example.com','password':'very-secure-password'}
    assert client.post('/api/auth/register',json=payload).status_code==200
    assert client.post('/api/auth/register',json=payload).status_code==409
    assert client.post('/api/auth/login',json={'email':payload['email'],'password':'wrong-password'}).status_code==401


def test_global_location_search_and_coordinate_weather(client,monkeypatch):
    async def fake_search(query):
        assert query == 'Tokyo'
        return [{'name':'Tokyo','region':'Tokyo','country':'Japan','display_name':'Tokyo, Japan','latitude':35.6762,'longitude':139.6503,'type':'city','image':None}]
    async def fake_weather(name,latitude=None,longitude=None):
        assert (name,latitude,longitude)==('Tokyo',35.6762,139.6503)
        return {'location':{'name':name,'latitude':latitude,'longitude':longitude},'available':True,'forecast':{'current':{'temperature_2m':18}}}
    monkeypatch.setattr(main,'search_locations',fake_search)
    monkeypatch.setattr(main,'weather',fake_weather)
    result=client.get('/api/locations/search?q=Tokyo')
    assert result.status_code==200 and result.json()['results'][0]['country']=='Japan'
    details=client.get('/api/locations/details',params={'name':'Tokyo','latitude':35.6762,'longitude':139.6503})
    assert details.status_code==200 and details.json()['location']['longitude']==139.6503
