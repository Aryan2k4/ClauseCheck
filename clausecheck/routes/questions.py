"""Scoped questions, evaluation, feedback, escalations and notifications."""

import json
from typing import Any, Literal
from uuid import UUID

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, insert, select, update

from fetch_models import ROOT

from ..contracts import Answer, Vote
from ..contracts import Query as Ask
from ..repository import Row, mine, now, one, page, timeline, transition, uid
from ..schema_v1 import history, notes, tickets
from ..security import actor, manager

router = APIRouter(prefix="/api")


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    message: str = Field(min_length=1, max_length=2000)


@router.post("/ask", response_model=Answer)
def ask(data: Ask, req: Request, user: Row = Depends(actor)) -> Row:
    app = req.app.state
    app.db.throttle("ask", user["id"], app.settings.query_limit)
    if not app.capacity.acquire(blocking=False):
        raise HTTPException(503, "The search engine is busy. Retry in a moment.")
    try:
        prior = None
        if data.context:
            with app.db.begin() as c:
                row = one(c, select(history).where(mine(user), history.c.id == str(data.context)))
                prior = {**row["result"], "original": row["question"]}
        result = app.catalogue.ask(user, data.question, data.mode, prior)
        result = Answer.model_validate(result).model_dump(mode="json")
        with app.db.begin() as c:
            c.execute(
                insert(history).values(
                    id=result["request_id"],
                    owner=user["id"],
                    workspace=user["workspace"],
                    question=data.question,
                    result=result,
                    status=result["status"],
                    staff=user["role"] != "student",
                    context=str(data.context) if data.context else None,
                    ms=result["latency_ms"],
                    created=now(),
                )
            )
        return result
    finally:
        app.capacity.release()


@router.get("/questions")
def recent(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=100),
    user: Row = Depends(actor),
) -> Row:
    with req.app.state.db.begin() as c:
        return page(
            c,
            select(
                history.c.id, history.c.question, history.c.status, history.c.created, history.c.feedback
            )
            .where(mine(user))
            .order_by(history.c.created.desc(), history.c.id),
            offset,
            limit,
        )


@router.get("/questions/{identity}")
def previous(identity: UUID, req: Request, user: Row = Depends(actor)) -> Row:
    with req.app.state.db.begin() as c:
        row = one(c, select(history).where(mine(user), history.c.id == str(identity)))
        row["escalated"] = bool(c.scalar(select(tickets.c.id).where(tickets.c.question_id == row["id"])))
    return row


@router.post("/feedback/{identity}")
def rate(identity: UUID, data: Vote, req: Request, user: Row = Depends(actor)) -> Row:
    with req.app.state.db.begin() as c:
        if not c.execute(
            update(history).where(mine(user), history.c.id == str(identity)).values(feedback=data.value)
        ).rowcount:
            raise HTTPException(404, "Record not found.")
    return {"recorded": data.value}


@router.get("/feedback")
def feedback(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=50),
    user: Row = Depends(manager),
) -> Row:
    with req.app.state.db.begin() as c:
        data = page(
            c,
            select(
                history.c.question,
                history.c.feedback,
                history.c.status,
                history.c.result,
                history.c.created,
            )
            .where(history.c.workspace == user["workspace"], history.c.feedback.is_not(None))
            .order_by(history.c.created.desc(), history.c.id),
            offset,
            limit,
        )
    for row in data["items"]:
        result = row.pop("result")
        row.update(answer=result["answer"], citations=result["citations"])
    return data


@router.post("/escalations/{question_id}", status_code=201)
def escalate(question_id: UUID, data: Message, req: Request, user: Row = Depends(actor)) -> Row:
    if user["role"] != "student":
        raise HTTPException(403, "Student account required.")
    identity = uid()
    with req.app.state.db.begin() as c:
        question = one(c, select(history).where(mine(user), history.c.id == str(question_id)))
        if question["status"] == "answered":
            raise HTTPException(409, "Rate the answer or ask a more specific question.")
        c.execute(
            insert(tickets).values(
                id=identity,
                owner=user["id"],
                workspace=user["workspace"],
                question_id=str(question_id),
                message=data.message,
                status="open",
                created=now(),
            )
        )
        transition(c, user["workspace"], identity, "open", user["id"])
    return {"id": identity, "status": "open"}


def ticket_scope(user: Row) -> Any:
    scope = tickets.c.workspace == user["workspace"]
    return scope & (tickets.c.owner == user["id"]) if user["role"] == "student" else scope


@router.get("/escalations")
def escalations(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(15, ge=1, le=50),
    user: Row = Depends(actor),
) -> Row:
    with req.app.state.db.begin() as c:
        data = page(
            c,
            select(tickets, history.c.question)
            .join(history, history.c.id == tickets.c.question_id)
            .where(ticket_scope(user))
            .order_by(tickets.c.created.desc(), tickets.c.id),
            offset,
            limit,
        )
        for row in data["items"]:
            row.pop("owner")
            row["timeline"] = timeline(c, user, row["id"])
        return data


@router.post("/escalations/{identity}/respond")
def reply(identity: UUID, data: Message, req: Request, user: Row = Depends(manager)) -> Row:
    with req.app.state.db.begin() as c:
        item = one(
            c, select(tickets).where(ticket_scope(user), tickets.c.id == str(identity)).with_for_update()
        )
        if item["status"] != "open":
            raise HTTPException(409, "This request already has a response.")
        changed = c.execute(
            update(tickets)
            .where(tickets.c.id == item["id"], tickets.c.status == "open")
            .values(reply=data.message, status="resolved")
        )
        if not changed.rowcount:
            raise HTTPException(409, "This request already has a response.")
        transition(c, user["workspace"], item["id"], "resolved", user["id"])
        c.execute(
            insert(notes).values(
                id=uid(),
                owner=item["owner"],
                workspace=user["workspace"],
                ticket=item["id"],
                seen=False,
                created=now(),
            )
        )
    return {"status": "resolved"}


@router.get("/notifications")
def inbox(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user: Row = Depends(actor),
) -> Row:
    scope = (notes.c.workspace == user["workspace"]) & (notes.c.owner == user["id"])
    with req.app.state.db.begin() as c:
        items = page(
            c,
            select(notes, history.c.question, tickets.c.reply)
            .join(tickets, notes.c.ticket == tickets.c.id)
            .join(history, tickets.c.question_id == history.c.id)
            .where(scope)
            .order_by(notes.c.created.desc(), notes.c.id),
            offset,
            limit,
        )
        items["unread"] = c.scalar(
            select(func.count()).select_from(notes).where(scope, notes.c.seen.is_(False))
        )
        return items


@router.post("/notifications/{identity}")
def mark(identity: UUID, req: Request, user: Row = Depends(actor)) -> Row:
    with req.app.state.db.begin() as c:
        found = c.execute(
            update(notes)
            .where(
                notes.c.workspace == user["workspace"],
                notes.c.owner == user["id"],
                notes.c.id == str(identity),
            )
            .values(seen=True)
        )
        if not found.rowcount:
            raise HTTPException(404, "Record not found.")
    return {"seen": True}


@router.get("/stats")
def stats(req: Request, user: Row = Depends(manager)) -> Row:
    app = req.app.state
    with app.db.begin() as c:
        rows = c.execute(
            select(history.c.status, history.c.feedback, history.c.ms)
            .where(history.c.workspace == user["workspace"])
            .order_by(history.c.created.desc())
            .limit(200)
        ).all()
    return dict(
        queries=len(rows),
        answered=sum(x.status == "answered" for x in rows),
        partial=sum(x.status == "partial" for x in rows),
        helpful=sum(x.feedback == "up" for x in rows),
        rated=sum(bool(x.feedback) for x in rows),
        p95_ms=round(float(np.percentile([x.ms for x in rows], 95)), 1) if rows else None,
        worker=app.worker.is_alive(),
        database=app.db.engine.dialect.name,
    )


@router.get("/evaluation")
def evaluation(
    req: Request,
    split: Literal[
        "dev", "holdout", "first-run", "challenge-before", "challenge", "independent"
    ] = "holdout",
    user: Row = Depends(manager),
) -> Row:
    path = ROOT / "reports" / f"{split}.json"
    if not path.is_file():
        raise HTTPException(404, "Evaluation missing.")
    report = json.loads(path.read_text(encoding="utf8"))
    idx = req.app.state.catalogue.snapshot(user)
    return {
        "summary": report["summary"],
        "matches_current": bool(idx and report["summary"]["snapshot"] == idx.snapshot),
        "cases": [
            {
                k: r[k]
                for k in (
                    "question",
                    "expected",
                    "required",
                    "passed",
                    "answer",
                    "method",
                    "reason",
                    "positions",
                )
            }
            for r in report["cases"]
        ],
    }
