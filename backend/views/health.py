from models import Attempt


async def health():
    await Attempt.exists()
    return {"status": "ok"}
