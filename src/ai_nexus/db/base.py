from sqlalchemy.orm import DeclarativeBase

# Must match the embedding model (BAAI/bge-small-en-v1.5 -> 384 dimensions).
EMBEDDING_DIMENSIONS = 384


class Base(DeclarativeBase):
    pass
