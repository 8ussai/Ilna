from dataclasses import dataclass
from typing import Callable, Optional, Union

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.accounts.models import User
from backend.blog.models import Post, PostVote, Reply, ReplyVote
from backend.blog.schemas import PostVoteResult
from backend.notifications.service import NotificationType, sync_vote_notification


def toggle_vote(db: Session, existing, vote_dir: int, new_vote: Callable[[], object]) -> tuple[str, int]:
    """Add, remove (same direction again) or flip a vote. Returns (message, the user's vote now). Doesn't commit."""
    if existing is None:
        db.add(new_vote())
        return "Vote added.", vote_dir

    if existing.vote_dir == vote_dir:
        db.delete(existing)
        return "Vote removed.", 0

    existing.vote_dir = vote_dir
    return "Vote updated.", vote_dir


# None if vote_dir is 1 or -1, else the error to show
def check_vote_dir(vote_dir: int) -> Optional[str]:
    return None if vote_dir in (1, -1) else "vote_dir must be 1 (upvote) or -1 (downvote)."


# a 422 unless vote_dir is 1 or -1
def require_valid_vote(vote_dir: int) -> None:
    if error := check_vote_dir(vote_dir):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=error)


@dataclass(frozen=True)
class VoteTarget:
    """What a vote is on: a post or a reply, and who is told about it."""

    vote_model: type
    # the vote table's column that points at the target
    column: str
    target_id: int
    owner_id: int
    notice_type: NotificationType
    post_id: int
    reply_id: Optional[int] = None

    # the votes on the target, optionally only one user's
    def votes(self, db: Session, user_id: Optional[int] = None):
        query = db.query(self.vote_model).filter(getattr(self.vote_model, self.column) == self.target_id)
        return query if user_id is None else query.filter(self.vote_model.user_id == user_id)


def vote_target(target: Union[Post, Reply]) -> VoteTarget:
    """A post or reply as something to vote on."""
    if isinstance(target, Post):
        return VoteTarget(PostVote, "post_id", target.id, target.user_id, NotificationType.post_vote, target.id)
    return VoteTarget(
        ReplyVote, "reply_id", target.id, target.user_id, NotificationType.reply_vote, target.post_id, target.id
    )


def cast_vote(db: Session, voter: User, vote_dir: int, target: VoteTarget) -> PostVoteResult:
    """Adds, flips or takes back the voter's vote, keeps the owner's notification in step, and commits.
    Returns the voter's vote and the new score."""
    existing = target.votes(db, voter.id).first()
    message, my_vote = toggle_vote(
        db,
        existing,
        vote_dir,
        lambda: target.vote_model(**{target.column: target.target_id}, user_id=voter.id, vote_dir=vote_dir),
    )
    sync_vote_notification(
        db,
        owner_id=target.owner_id,
        actor_id=voter.id,
        type=target.notice_type,
        post_id=target.post_id,
        reply_id=target.reply_id,
        vote_dir=my_vote,
    )
    db.commit()

    score = target.votes(db).with_entities(func.coalesce(func.sum(target.vote_model.vote_dir), 0)).scalar()
    return PostVoteResult(message=message, vote_dir=my_vote, votes_count=score)
