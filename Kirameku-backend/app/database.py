from sqlmodel import SQLModel, create_engine, Session, select
from app.config import DATABASE_URL
from app.models import Project, SiteConfig
from app.project_defaults import default_projects

engine = create_engine(DATABASE_URL, echo=False, pool_pre_ping=True)


def init_db():
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        marker = session.exec(
            select(SiteConfig).where(SiteConfig.key == "projects_bootstrapped_v1")
        ).first()
        if marker is None:
            if session.exec(select(Project.id).limit(1)).first() is None:
                session.add_all(default_projects())
            session.add(SiteConfig(
                key="projects_bootstrapped_v1",
                value="1",
                description="项目初始数据已处理；避免删除后再次导入",
            ))
            session.commit()


def get_session():
    with Session(engine) as session:
        yield session
