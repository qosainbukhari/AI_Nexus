from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import (
    ConflictException,
    UnauthorizedException,
)
from ai_nexus.core.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    verify_password,
)
from ai_nexus.models.user import User
from ai_nexus.repositories.user_repository import UserRepository
from ai_nexus.schemas.token import TokenResponse
from ai_nexus.schemas.user import UserLogin, UserRegister


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_repository = UserRepository(session)

    async def register(self, data: UserRegister) -> User:
        email = str(data.email).strip().lower()

        hashed_password = await hash_password(data.password)

        try:
            existing_user = await self.user_repository.get_by_email(email)

            if existing_user is not None:
                raise ConflictException("Email already registered")

            user = await self.user_repository.create(
                name=data.name,
                email=email,
                hashed_password=hashed_password,
            )

            await self.session.commit()

            return user

        except IntegrityError as exc:
            await self.session.rollback()

            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise ConflictException("Email already registered") from exc

            raise

        except Exception:
            await self.session.rollback()
            raise

    async def login(self, data: UserLogin) -> TokenResponse:
        email = str(data.email).strip().lower()

        user = await self.user_repository.get_by_email(email)

        if user is None:
            await verify_password(data.password, DUMMY_HASH)
            raise UnauthorizedException()

        is_valid = await verify_password(
            data.password,
            user.hashed_password,
        )

        if not is_valid:
            raise UnauthorizedException()

        if not user.is_active:
            raise UnauthorizedException()

        settings = get_settings()

        access_token = create_access_token(user.id)

        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=settings.access_token_expire_minutes * 60,
        )
