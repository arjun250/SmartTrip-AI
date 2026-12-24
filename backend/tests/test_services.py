from datetime import date
from types import SimpleNamespace
from app.services import make_itinerary
from app.core.config import settings
from app.main import destinations


def test_itinerary_fallback_has_one_day_per_trip_day(monkeypatch):
    monkeypatch.setattr(settings,'openai_api_key','')
    trip=SimpleNamespace(start_date=date(2027,2,1),end_date=date(2027,2,3),destination='Jaipur',origin='',budget=9000,travelers=2,preferences='history',transport_preference='Car')
    days=make_itinerary(trip)
    assert len(days)==3
    assert days[0]['date']=='2027-02-01' and days[-1]['estimated_cost']==3000


def _journey(origin='Delhi', destination='Manali', outbound=8, returning=8, mode='Car', end=date(2027,1,15)):
    return SimpleNamespace(origin=origin,destination=destination,start_date=date(2027,1,10),end_date=end,budget=30000,travelers=2,preferences='adventure',travel_type='friends',transport_preference=mode,accommodation_preference='Flexible',outbound_duration_hours=outbound,return_duration_hours=returning,outbound_distance_km=540 if mode=='Car' else None,return_distance_km=545 if mode=='Car' else None)


def test_end_to_end_schedule_reserves_outbound_arrival_sightseeing_and_return(monkeypatch):
    monkeypatch.setattr(settings,'openai_api_key','')
    days=make_itinerary(_journey())
    assert [x['section'] for x in days]==['outbound_journey','destination_arrival','sightseeing','sightseeing','sightseeing','return_journey']
    assert days[0]['date']=='2027-01-10' and 'Delhi to Manali' in days[0]['morning']
    assert days[1]['date']=='2027-01-11' and 'Arrive in Manali' in days[1]['morning']
    assert days[2]['date']=='2027-01-12'
    assert days[-1]['date']=='2027-01-15' and days[-1]['journey']['destination']=='Delhi'
    assert days[0]['journey']['estimated_distance_km']==540


def test_longer_outbound_duration_reduces_sightseeing_days(monkeypatch):
    monkeypatch.setattr(settings,'openai_api_key','')
    short=make_itinerary(_journey(outbound=8))
    long=make_itinerary(_journey(outbound=30))
    assert short[1]['section']=='destination_arrival' and short[2]['section']=='sightseeing'
    assert long[1]['section']=='outbound_journey' and long[2]['section']=='destination_arrival'
    assert [d['date'] for d in long if d['section']=='sightseeing']==['2027-01-13','2027-01-14']


def test_nonroad_mode_does_not_invent_distance_or_schedules(monkeypatch):
    monkeypatch.setattr(settings,'openai_api_key','')
    days=make_itinerary(_journey(destination='Goa',outbound=3,returning=None,mode='Flight'))
    assert days[0]['journey']['transportation']=='Flight'
    assert days[0]['journey']['estimated_distance_km'] is None
    assert days[-1]['section']=='return_journey'
    assert 'duration is unconfirmed' in days[-1]['morning']


def test_impossible_return_window_has_no_sightseeing(monkeypatch):
    monkeypatch.setattr(settings,'openai_api_key','')
    trip=_journey(destination='Mumbai',outbound=30,end=date(2027,1,11))
    days=make_itinerary(trip)
    assert all(day['section']!='sightseeing' for day in days)
    assert days[-1]['section']=='journey_conflict'


def test_destination_catalog_keeps_search_and_details():
    all_destinations=destinations()
    original_destinations={'Manali','Jaipur','Varkala','Rishikesh','Udaipur'}
    assert original_destinations<={item['name'] for item in all_destinations}
    manali=next(item for item in all_destinations if item['name']=='Manali')
    assert manali['image'] and manali['description'] and manali['best_time'] and manali['budget']
    assert 'Hidimba Devi Temple' in manali['attractions']
    assert manali['recommendations']
    assert [item['name'] for item in destinations('Jaipur')]==['Jaipur']
    assert [item['name'] for item in destinations('Del')]==['Delhi']
    assert [item['name'] for item in destinations('dEL')]==['Delhi']
    assert [item['name'] for item in destinations('nowhere-city')]==[]
