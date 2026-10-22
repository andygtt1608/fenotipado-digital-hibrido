from fastapi import FastAPI
from pydantic import BaseModel
from server.database import initialize_database, save_session


app = FastAPI(
    title="Fenotipado Digital API",
    version="0.2.0",
)

initialize_database()


@app.get("/")
def root():
    return {
        "app": "Fenotipado Digital",
        "status": "ok",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
    }


class SessionPayload(BaseModel):
    participant_id: str
    session_id: str
    task_type: str
    task_difficulty: str
    condition: str
    study_phase: str
    nback_form: str = ""
    task_version: str = "legacy"

    # Trazabilidad metodológica
    pipeline_version: str | None = None
    feature_version: str | None = None
    summary_version: str | None = None
    iad_version: str | None = None

    # Calidad de observación
    window_count: int | None = None
    observed_duration_sec: float | None = None
    observation_quality: str | None = None
    observation_quality_reason: str | None = None

    # Indicadores procesados
    iad_score: float | None = None
    behavioral_load_score: float | None = None
    activity_score: float | None = None


@app.post("/sessions")
def receive_session(session: SessionPayload):

    stored = save_session(
        participant_id=session.participant_id,
        session_id=session.session_id,
        task_type=session.task_type,
        task_difficulty=session.task_difficulty,
        condition=session.condition,
        study_phase=session.study_phase,
        nback_form=session.nback_form,
        task_version=session.task_version,

        pipeline_version=session.pipeline_version,
        feature_version=session.feature_version,
        summary_version=session.summary_version,
        iad_version=session.iad_version,

        window_count=session.window_count,
        observed_duration_sec=session.observed_duration_sec,
        observation_quality=session.observation_quality,
        observation_quality_reason=session.observation_quality_reason,

        iad_score=session.iad_score,
        behavioral_load_score=session.behavioral_load_score,
        activity_score=session.activity_score,
    )

    return { 
        "status": "stored" if stored else "already_stored",
        "session": session.model_dump(),
    }