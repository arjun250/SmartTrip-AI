import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app

@pytest.fixture(autouse=True)
def offline_ai(monkeypatch):
    import app.main as main
    def itinerary(trip):
        count=(trip.end_date-trip.start_date).days+1
        from datetime import timedelta
        return [{'day':i+1,'date':str(trip.start_date+timedelta(days=i)),'morning':'Visit a local attraction after checking current hours.','afternoon':'Explore a nearby cultural site.','evening':'Choose a locally recommended dinner spot.','transport':'Check local transit before travel.','estimated_cost':round(trip.budget/count)} for i in range(count)]
    monkeypatch.setattr(main,'make_itinerary',itinerary)
    monkeypatch.setattr(main,'chat_reply',lambda messages,trip_context='':'Test travel response using the saved trip context.')

@pytest.fixture()
def client():
    engine = create_engine('sqlite://', connect_args={'check_same_thread':False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    def override_db():
        db=TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db]=override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()

@pytest.fixture()
def account(client):
    response=client.post('/api/auth/register',json={'name':'Traveler','email':'traveler@example.com','password':'very-secure-password'})
    assert response.status_code==200
    return {'Authorization':f"Bearer {response.json()['token']}"}
