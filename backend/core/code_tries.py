from sqlalchemy import update
from sqlalchemy.orm import Session

from backend import config


# Uses up one of a 6-digit code's OTP_MAX_ATTEMPTS tries before the code is checked, in a single UPDATE.
# Checking the count and adding to it as two steps let requests sent at the same moment all pass the check;
# here only the requests that find a try left get one. False when none was left.
# A right code sets the count back to 0, so only wrong ones end up counted.
def take_code_try(db: Session, model, row_id: int, attempts_column) -> bool:
    taken = db.execute(
        update(model)
        .where(model.id == row_id, attempts_column < config.OTP_MAX_ATTEMPTS)
        .values({attempts_column: attempts_column + 1})
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    return taken == 1
