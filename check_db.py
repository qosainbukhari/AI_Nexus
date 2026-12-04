import asyncio

from sqlalchemy import text

from ai_nexus.db.database import AsyncSessionLocal, engine


async def main():
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1"))

            print(result.scalar_one())

    finally:
        await engine.dispose()


asyncio.run(main())
