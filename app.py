from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse

from typing import Optional, List
from datetime import datetime
from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlmodel import SQLModel, Field, create_engine, Session, select
import uvicorn

DATABASE_URL = "sqlite:///./cura_mvp.db"
engine = create_engine(DATABASE_URL, echo=False)

app = FastAPI(title="CuraLink", version="0.1")

# Allow local frontend (adjust origin as necessary)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Templates & Static ---
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# -----------------
# Database models
# -----------------
class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    email: str
    role: str  # 'patient' or 'researcher'
    location: Optional[str] = None
    bio: Optional[str] = None
    conditions: Optional[str] = None

class ClinicalTrial(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    condition: str
    phase: Optional[str] = None
    status: Optional[str] = "recruiting"
    location: Optional[str] = None
    contact_email: Optional[str] = None
    summary: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    created_by: Optional[int] = None

class Publication(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    abstract: Optional[str] = None
    url: Optional[str] = None
    keywords: Optional[str] = None
    published_at: Optional[datetime] = None

class Expert(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    affiliation: Optional[str] = None
    specialties: Optional[str] = None
    email: Optional[str] = None
    bio: Optional[str] = None

class Favorite(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int
    item_type: str
    item_id: int
    added_at: datetime = Field(default_factory=datetime.utcnow)

# -----------------
# Pydantic Schemas
# -----------------
class RegisterSchema(BaseModel):
    name: str
    email: str
    role: str
    location: Optional[str] = None
    bio: Optional[str] = None
    conditions: Optional[str] = None

class TrialCreateSchema(BaseModel):
    title: str
    condition: str
    phase: Optional[str] = None
    status: Optional[str] = "recruiting"
    location: Optional[str] = None
    contact_email: Optional[str] = None
    summary: Optional[str] = None
    created_by: Optional[int] = None

class FavoriteSchema(BaseModel):
    user_id: int
    item_type: str
    item_id: int


class PublicationCreate(BaseModel):
    title: str
    author: str
    journal: str
    year: int


class ExpertCreate(BaseModel):
    name: str
    field: str
    institution: str

# -----------------
# Database init
# -----------------
def init_db():
    SQLModel.metadata.create_all(engine)

@app.on_event("startup")
def on_startup():
    init_db()
    with Session(engine) as session:
        if not session.exec(select(User)).first():
            session.add(User(name="Alice Patient", email="alice@example.com", role="patient", conditions="lung cancer"))
            session.add(User(name="Dr. Bob", email="bob@example.com", role="researcher", bio="Oncologist studying immunotherapy"))
            session.commit()
        if not session.exec(select(ClinicalTrial)).first():
            trial = ClinicalTrial(title="Lung Cancer Immunotherapy Trial", condition="lung cancer", phase="Phase 2", status="recruiting", location="Mumbai, India", contact_email="trials@example.org", summary="Study on next-gen immunotherapy for lung cancer.")
            session.add(trial)
            session.commit()
        if not session.exec(select(Publication)).first():
            pub = Publication(title="Advances in Lung Cancer Treatment", abstract="A comprehensive review of recent advances in lung cancer treatment.", url="http://example.org/pub1", keywords="lung cancer, treatment", published_at=datetime(2023, 5, 20))
            session.add(pub)
            session.commit()
        if not session.exec(select(Expert)).first():
            expert = Expert(name="Dr. Carol", affiliation="City Hospital", specialties="lung cancer, immunotherapy", email="carol@example.com")
            session.add(expert)
            session.commit()
        if not session.exec(select(Favorite)).first():
            fav = Favorite(user_id=1, item_type="trial", item_id=1)
            session.add(fav)
            session.commit()
    
        

# -----------------
# Session helper
# -----------------
def get_session():
    with Session(engine) as session:
        yield session

# --- Routes ---


@app.get("/", response_class=HTMLResponse)
def landing_page(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

# -----------------
# API Endpoints
# -----------------
@app.post("/register")
def register(payload: RegisterSchema, session: Session = Depends(get_session)):
    if session.exec(select(User).where(User.email == payload.email)).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(**payload.dict())
    session.add(user)
    session.commit()
    session.refresh(user)
    return {"status": "ok", "user": user}

@app.get("/users/{user_id}")
def get_user(user_id: int, session: Session = Depends(get_session)):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user

@app.post("/trials")
def create_trial(payload: TrialCreateSchema, session: Session = Depends(get_session)):
    trial = ClinicalTrial(**payload.dict())
    session.add(trial)
    session.commit()
    session.refresh(trial)
    return {"status": "ok", "trial": trial}

@app.get("/trials")
def list_trials(q: Optional[str] = Query(None), condition: Optional[str] = Query(None), status: Optional[str] = Query(None), session: Session = Depends(get_session)):
    results = session.exec(select(ClinicalTrial)).all()
    if q:
        q = q.lower()
        results = [r for r in results if q in r.title.lower() or (r.summary and q in r.summary.lower())]
    if condition:
        condition = condition.lower()
        results = [r for r in results if condition in (r.condition or "").lower()]
    if status:
        results = [r for r in results if (r.status or "").lower() == status.lower()]
    return results


@app.post("/publications", response_model=Publication)
def add_publication(publication: PublicationCreate):
    with Session(engine) as session:
        new_pub = Publication(**publication.dict())
        session.add(new_pub)
        session.commit()
        session.refresh(new_pub)
        return new_pub

@app.get("/publications")
def list_publications(q: Optional[str] = Query(None), session: Session = Depends(get_session)):
    pubs = session.exec(select(Publication)).all()
    if q:
        q = q.lower()
        pubs = [p for p in pubs if q in p.title.lower() or (p.abstract and q in p.abstract.lower())]
    return pubs


@app.post("/experts", response_model=Expert)
def add_expert(expert: ExpertCreate):
    with Session(engine) as session:
        new_expert = Expert(**expert.dict())
        session.add(new_expert)
        session.commit()
        session.refresh(new_expert)
        return new_expert

@app.get("/experts")
def list_experts(q: Optional[str] = Query(None), specialty: Optional[str] = Query(None), session: Session = Depends(get_session)):
    exs = session.exec(select(Expert)).all()
    if q:
        q = q.lower()
        exs = [e for e in exs if q in e.name.lower() or (e.bio and q in e.bio.lower())]
    if specialty:
        specialty = specialty.lower()
        exs = [e for e in exs if e.specialties and specialty in e.specialties.lower()]
    return exs

@app.post("/favorites")
def add_favorite(payload: FavoriteSchema, session: Session = Depends(get_session)):
    fav = Favorite(**payload.dict())
    session.add(fav)
    session.commit()
    session.refresh(fav)
    return {"status": "ok", "favorite": fav}

@app.get("/favorites/{user_id}")
def get_favorites(user_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Favorite).where(Favorite.user_id == user_id)).all()

@app.get("/recommendations/{user_id}")
def recommendations(user_id: int, session: Session = Depends(get_session)):
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    conds = (user.conditions or "").lower().split(",")
    conds = [c.strip() for c in conds if c.strip()]
    trials = session.exec(select(ClinicalTrial)).all()
    pubs = session.exec(select(Publication)).all()
    experts = session.exec(select(Expert)).all()
    matched_trials = [t for t in trials if any(c in (t.condition or "") for c in conds)] if conds else trials
    matched_pubs = [p for p in pubs if any(c in (p.keywords or "") for c in conds)] if conds else pubs
    matched_experts = [e for e in experts if any(c in (e.specialties or "") for c in conds)] if conds else experts
    return {"trials": matched_trials, "publications": matched_pubs, "experts": matched_experts}

# -----------------
# Frontend Routes
# -----------------


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, session: Session = Depends(get_session)):
    users = session.exec(select(User)).all()
    trials = session.exec(select(ClinicalTrial)).all()
    publications = session.exec(select(Publication)).all()
    experts = session.exec(select(Expert)).all()
    favorites = session.exec(select(Favorite)).all()
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "users": users,
            "trials": trials,
            "publications": publications,
            "experts": experts,
            "favorites": favorites
        },
    )


@app.get("/add_user", response_class=HTMLResponse)
def add_user_form(request: Request):
    return templates.TemplateResponse("add_user.html", {"request": request})


@app.post("/add_user")
def add_user_post(
    request: Request,
    name: str = Form(...),
    email: str = Form(...),
    role: str = Form(...),
    location: str = Form(None),
    bio: str = Form(None),
    conditions: str = Form(None),
    session: Session = Depends(get_session),
):
    user = User(name=name, email=email, role=role,
                location=location, bio=bio, conditions=conditions)
    session.add(user)
    session.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/add_trial", response_class=HTMLResponse)
def add_trial_form(request: Request):
    return templates.TemplateResponse("add_trial.html", {"request": request})


@app.post("/add_trial")
def add_trial_post(
    request: Request,
    title: str = Form(...),
    condition: str = Form(...),
    phase: str = Form(None),
    status: str = Form("recruiting"),
    location: str = Form(None),
    contact_email: str = Form(None),
    summary: str = Form(None),
    created_by: int = Form(None),
    session: Session = Depends(get_session),
):
    trial = ClinicalTrial(
        title=title, condition=condition, phase=phase, status=status,
        location=location, contact_email=contact_email, summary=summary,
        created_by=created_by
    )
    session.add(trial)
    session.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/add_publication", response_class=HTMLResponse)
def add_publication_form(request: Request):
    return templates.TemplateResponse("add_publication.html", {"request": request})


@app.post("/add_publication")
def add_publication_post(
    request: Request,
    title: str = Form(...),
    abstract: str = Form(None),
    url: str = Form(None),
    keywords: str = Form(None),
    session: Session = Depends(get_session),
):
    pub = Publication(title=title, abstract=abstract,
                      url=url, keywords=keywords)
    session.add(pub)
    session.commit()
    return RedirectResponse(url="/dashboard", status_code=303)


@app.get("/add_expert", response_class=HTMLResponse)
def add_expert_form(request: Request):
    return templates.TemplateResponse("add_expert.html", {"request": request})


@app.post("/add_expert")
def add_expert_post(
    request: Request,
    name: str = Form(...),
    affiliation: str = Form(None),
    specialties: str = Form(None),
    email: str = Form(None),
    bio: str = Form(None),
    session: Session = Depends(get_session),
):
    expert = Expert(name=name, affiliation=affiliation,
                    specialties=specialties, email=email, bio=bio)
    session.add(expert)
    session.commit()
    return RedirectResponse(url="/dashboard", status_code=303)





@app.get("/ping")
def ping():
    return {"pong": True, "time": datetime.utcnow().isoformat()}

if __name__ == "__main__":
    print("🚀 Starting CuraLink backend on http://127.0.0.1:8000 ...")
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
