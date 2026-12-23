from collections.abc import Generator
from contextlib import contextmanager
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

admin_engine = create_engine(settings.DATABASE_ADMIN_URL, pool_pre_ping=True, future=True)
AdminSessionLocal = sessionmaker(bind=admin_engine, autoflush=False, autocommit=False, expire_on_commit=False)


def set_workspace_rls(db: Session, workspace_id: str | UUID) -> None:
    """Bind current transaction to a single workspace for PostgreSQL RLS."""
    db.execute(
        text("SELECT set_config('app.current_workspace_id', :wid, true)"),
        {"wid": str(workspace_id)},
    )


def get_db() -> Generator[Session, None, None]:
    """Yield a DB session using the non-superuser vistaro_app role."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def workspace_session(workspace_id: str | UUID) -> Generator[Session, None, None]:
    """Context manager for background workers that always enforces workspace RLS."""
    db = SessionLocal()
    try:
        set_workspace_rls(db, workspace_id)
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
