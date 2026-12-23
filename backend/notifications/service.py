import json
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from sqlalchemy.orm import Session

from backend.accounts.models import User
from backend.blog.models import Post, Reply
from backend.config import REMOVED_PREVIEW_CHARS
from backend.notifications.models import Notification


# what a notification is about
class NotificationType(str, Enum):
    post_vote = "post_vote"
    reply_vote = "reply_vote"
    post_reply = "post_reply"
    reply_reply = "reply_reply"
    # from the admin; the text lives in Notification.message
    post_removed = "post_removed"
    reply_removed = "reply_removed"
    admin_message = "admin_message"
    # from the admin when premium is turned on; the app writes the text in the reader's language
    premium_granted = "premium_granted"
    # a course shared with the reader by name; message holds the course id and title
    course_shared = "course_shared"
    # the admin removed the reader's public course; message holds its title, ID and the reason
    course_removed = "course_removed"


@dataclass(frozen=True)
class RemovalNotice:
    """What an author is told when the admin removes their post or reply. The notice has no post link (the post
    may be gone), so it carries what it needs: the #P/#R ref, the reason, a preview and, for a reply, its post."""

    type: NotificationType
    author_id: int
    ref: str
    reason: str
    content: str
    post_id: Optional[int] = None

    @classmethod
    def of_post(cls, post: Post, reason: str) -> "RemovalNotice":
        return cls(NotificationType.post_removed, post.user_id, f"P{post.id}", reason, post.content)

    @classmethod
    def of_reply(cls, reply: Reply, reason: str) -> "RemovalNotice":
        return cls(NotificationType.reply_removed, reply.user_id, f"R{reply.id}", reason, reply.content, reply.post_id)


def notify_removal(db: Session, notice: RemovalNotice, admin_account_id: int) -> None:
    """Tells an author the admin removed their post or reply; the admin's own posts tell nobody. Doesn't commit."""
    if notice.author_id == admin_account_id:
        return
    message = {
        "ref": notice.ref,
        "reason": notice.reason,
        "preview": notice.content[:REMOVED_PREVIEW_CHARS],
        "post_id": notice.post_id,
    }
    db.add(
        Notification(
            user_id=notice.author_id,
            actor_id=admin_account_id,
            type=notice.type.value,
            message=json.dumps(message, ensure_ascii=False),
        )
    )


@dataclass(frozen=True)
class VoteEvent:
    """A vote someone now has on a post or reply: 1, -1, or 0 once taken back."""

    type: NotificationType
    owner_id: int
    voter_id: int
    post_id: int
    reply_id: Optional[int]
    vote_dir: int


def sync_vote_notification(db: Session, vote: VoteEvent) -> None:
    """Keep one notification per vote: added with the vote, updated when it flips, removed with it.
    Removing it on un-vote means toggling a vote again and again can't flood the owner. Doesn't commit."""
    if vote.owner_id == vote.voter_id:
        return
    # nobody reads the hidden admin account's notifications
    owner = db.get(User, vote.owner_id)
    if owner is None or owner.is_system:
        return

    existing = (
        db.query(Notification)
        .filter(
            Notification.user_id == vote.owner_id,
            Notification.actor_id == vote.voter_id,
            Notification.type == vote.type.value,
            Notification.post_id == vote.post_id,
            Notification.reply_id.is_(None) if vote.reply_id is None else Notification.reply_id == vote.reply_id,
        )
        .first()
    )

    if vote.vote_dir == 0:
        if existing:
            db.delete(existing)
    elif existing:
        existing.vote_dir = vote.vote_dir
    else:
        db.add(
            Notification(
                user_id=vote.owner_id,
                actor_id=vote.voter_id,
                type=vote.type.value,
                post_id=vote.post_id,
                reply_id=vote.reply_id,
                vote_dir=vote.vote_dir,
            )
        )


def notify_new_reply(db: Session, reply: Reply, post: Post, parent: Optional[Reply]) -> None:
    """Tell the parent reply's author someone answered them, and the post's author their post got a reply.
    Each person is told once, and never about their own reply. Call after flushing so reply.id is set."""
    notified = {reply.user_id}
    # nobody reads the hidden admin account's notifications
    if post.author.is_system:
        notified.add(post.user_id)

    if parent is not None and parent.user_id not in notified:
        db.add(
            Notification(
                user_id=parent.user_id,
                actor_id=reply.user_id,
                type=NotificationType.reply_reply.value,
                post_id=post.id,
                reply_id=reply.id,
            )
        )
        notified.add(parent.user_id)

    if post.user_id not in notified:
        db.add(
            Notification(
                user_id=post.user_id,
                actor_id=reply.user_id,
                type=NotificationType.post_reply.value,
                post_id=post.id,
                reply_id=reply.id,
            )
        )
