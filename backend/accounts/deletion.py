from sqlalchemy import inspect, or_
from sqlalchemy.orm import Session

from backend.accounts.models import User
from backend.admin.account import get_admin_account
from backend.blog.models import (
    Post,
    PostVote,
    Reply,
    ReplyVote,
    Report,
    ThreadAnonNumber,
)
from backend.blog.reply_removal import remove_reply
from backend.contact.models import ContactMessage
from backend.core.files import remove_files
from backend.courses.embeddings import delete_course_vectors, remove_vectors
from backend.courses.models import (
    Course,
    CourseMember,
    CourseShare,
    CourseShareResponse,
)
from backend.friends.models import Friend
from backend.notifications.models import Notification
from backend.study.models import QuizAttempt, StudyGeneration


def delete_account(db: Session, user: User) -> dict:
    """Removes the user and everything that is theirs, in one transaction. Commits.
    SQLite's own cascades are off, so each kind of row is removed here explicitly.
    Returns what was removed, for the admin log."""
    user_id = user.id
    courses = db.query(Course).filter(Course.user_id == user_id).all()
    course_ids = [course.id for course in courses]
    file_paths = [material.file_path for course in courses for material in course.materials]
    own_posts = db.query(Post).filter(Post.user_id == user_id).all()
    image_paths = [image.file_path for post in own_posts for image in post.images]

    replied_on_others = _remove_replies_on_others_posts(db, user_id, {post.id for post in own_posts})
    # their posts go with every reply, vote and notification on them (the ORM cascade)
    for post in own_posts:
        db.delete(post)
    db.flush()
    _delete_their_rows(db, user_id)
    _delete_reports_left_behind(db, user_id)
    # courses take their materials, transcripts, notes, links, summaries, quizzes and attempts with them
    for course in courses:
        db.delete(course)
    db.flush()
    db.expire(user)
    db.delete(user)
    db.commit()

    # after the commit, so a failed file or vector delete never leaves rows pointing at missing data
    remove_files(file_paths)
    remove_files(image_paths)
    for course_id in course_ids:
        remove_vectors(delete_course_vectors, course_id)
    return {
        "posts": len(own_posts),
        "replies_on_others_posts": replied_on_others,
        "courses": len(course_ids),
        "files": len(file_paths),
    }


def _remove_replies_on_others_posts(db: Session, user_id: int, own_post_ids: set[int]) -> int:
    """Removes the user's replies on other people's posts by the placeholder rule; returns how many there were."""
    admin_account_id = get_admin_account(db).id
    # newest first, so answers go before what they answer
    replies = (
        db.query(Reply)
        .filter(Reply.user_id == user_id, Reply.is_deleted.is_(False), Reply.post_id.notin_(own_post_ids))
        .order_by(Reply.id.desc())
        .all()
    )
    for reply in replies:
        # an earlier one in this loop may already have removed it as an emptied placeholder
        if not inspect(reply).was_deleted:
            # its answers may have just been removed above
            db.refresh(reply)
            remove_reply(db, reply, placeholder_owner_id=admin_account_id)
    return len(replies)


def _delete_their_rows(db: Session, user_id: int) -> None:
    """The user's votes, friends, thread numbers, notifications, AI usage, course memberships and shares,
    quiz results and contact messages."""
    db.query(PostVote).filter(PostVote.user_id == user_id).delete(synchronize_session=False)
    db.query(ReplyVote).filter(ReplyVote.user_id == user_id).delete(synchronize_session=False)
    # their friends list, and their place on everyone else's
    db.query(Friend).filter(or_(Friend.user_id == user_id, Friend.friend_id == user_id)).delete(
        synchronize_session=False
    )
    # their numbers in other threads; each post's counter keeps the numbers from being handed out again
    db.query(ThreadAnonNumber).filter(ThreadAnonNumber.user_id == user_id).delete(synchronize_session=False)
    db.query(Notification).filter(or_(Notification.user_id == user_id, Notification.actor_id == user_id)).delete(
        synchronize_session=False
    )
    db.query(StudyGeneration).filter(StudyGeneration.user_id == user_id).delete(synchronize_session=False)
    # courses they added, ignored, or that were shared with them by name, and their quiz results in others' courses
    db.query(CourseMember).filter(CourseMember.user_id == user_id).delete(synchronize_session=False)
    db.query(CourseShareResponse).filter(CourseShareResponse.user_id == user_id).delete(synchronize_session=False)
    db.query(CourseShare).filter(CourseShare.target_type == "user", CourseShare.target == str(user_id)).delete(
        synchronize_session=False
    )
    db.query(QuizAttempt).filter(QuizAttempt.user_id == user_id).delete(synchronize_session=False)
    db.query(ContactMessage).filter(ContactMessage.user_id == user_id).delete(synchronize_session=False)


def _delete_reports_left_behind(db: Session, user_id: int) -> None:
    """Reports the user made, and reports on anything that no longer exists or is now a placeholder."""
    db.query(Report).filter(Report.reporter_id == user_id).delete(synchronize_session=False)
    db.query(Report).filter(Report.post_id.isnot(None), Report.post_id.notin_(db.query(Post.id))).delete(
        synchronize_session=False
    )
    db.query(Report).filter(
        Report.reply_id.isnot(None),
        Report.reply_id.notin_(db.query(Reply.id).filter(Reply.is_deleted.is_(False))),
    ).delete(synchronize_session=False)
