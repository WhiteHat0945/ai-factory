import uvicorn

from . import config

if __name__ == "__main__":
    shown = "localhost" if config.HOST in ("127.0.0.1", "0.0.0.0") else config.HOST
    print(f"\nAgentic AI 102 is running. Open http://{shown}:{config.PORT} in your browser.")
    print("Press Ctrl+C here to stop it.\n", flush=True)
    if config.HOST not in ("127.0.0.1", "localhost", "::1"):
        print(
            "Careful: FACTORY_HOST opens the factory to your network without a sign-in and without\n"
            "encryption. Use phone access in Settings instead, which has both.\n", flush=True,
        )
    uvicorn.run(
        "backend.app:app", host=config.HOST, port=config.PORT, log_level="warning",
        timeout_graceful_shutdown=3,
    )
