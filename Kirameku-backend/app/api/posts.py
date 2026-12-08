from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.deps import get_session
from app.schemas import PostCreate, PostUpdate, PostOut, PostDetail
from app.services import post_service
from app.deps import get_current_admin

router = APIRouter(prefix="/api/posts", tags=["文章"])


@router.get("", response_model=list[PostOut])
def list_posts(
    status: str | None = None,
    category: str | None = None,
    tag: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=200),
    session: Session = Depends(get_session),
):
    if status not in (None, "", "published"):
        return []
    return post_service.get_posts(session, "published", category, tag, page, size)


@router.get("/admin/list", response_model=list[PostOut], dependencies=[Depends(get_current_admin)])
def admin_list_posts(
    status: str | None = None,
    category: str | None = None,
    tag: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=200),
    session: Session = Depends(get_session),
):
    return post_service.get_posts(session, status, category, tag, page, size)


@router.get("/count")
def post_count(status: str | None = None, session: Session = Depends(get_session)):
    if status not in (None, "", "published"):
        return {"count": 0}
    return {"count": post_service.count_posts(session, "published")}


@router.get("/admin/count", dependencies=[Depends(get_current_admin)])
def admin_post_count(status: str | None = None, session: Session = Depends(get_session)):
    return {"count": post_service.count_posts(session, status)}


@router.get("/admin/detail/{post_id}", response_model=PostDetail, dependencies=[Depends(get_current_admin)])
def admin_get_post_by_id(post_id: int, session: Session = Depends(get_session)):
    return post_service.get_post_by_id(session, post_id)


@router.get("/admin/slug/{slug}", response_model=PostDetail, dependencies=[Depends(get_current_admin)])
def admin_get_post_by_slug(slug: str, session: Session = Depends(get_session)):
    return post_service.get_post_by_slug(session, slug, published_only=False)


@router.get("/detail/{post_id}", response_model=PostDetail)
def get_post_by_id(post_id: int, session: Session = Depends(get_session)):
    return post_service.get_post_by_id(session, post_id, published_only=True)


@router.get("/{slug}", response_model=PostDetail)
def get_post(slug: str, session: Session = Depends(get_session)):
    return post_service.get_post_by_slug(session, slug)


@router.post("", response_model=PostOut)
def create_post(
    data: PostCreate,
    session: Session = Depends(get_session),
    _: dict = Depends(get_current_admin),
):
    return post_service.create_post(session, data)


@router.put("/{post_id}", response_model=PostOut)
def update_post(
    post_id: int,
    data: PostUpdate,
    session: Session = Depends(get_session),
    _: dict = Depends(get_current_admin),
):
    return post_service.update_post(session, post_id, data)


@router.post("/{post_id}/like")
def like_post(post_id: int, session: Session = Depends(get_session)):
    return post_service.toggle_like(session, post_id, unlike=False)


@router.post("/{post_id}/unlike")
def unlike_post(post_id: int, session: Session = Depends(get_session)):
    return post_service.toggle_like(session, post_id, unlike=True)


@router.delete("/{post_id}")
def delete_post(
    post_id: int,
    session: Session = Depends(get_session),
    _: dict = Depends(get_current_admin),
):
    post_service.delete_post(session, post_id)
    return {"ok": True}
