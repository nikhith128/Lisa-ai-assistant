import uvicorn

from lisa.settings import settings

if __name__ == "__main__":
    uvicorn.run(
        "lisa.api.app:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )
