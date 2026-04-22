import asyncio
from app.tools.execution.uv_executor import uv_run
import sys

async def main():
    print("Starting")
    try:
        async for line in uv_run("import time; time.sleep(999)", "/tmp", timeout=1):
            print(f"Got: {line}")
    except Exception as e:
        print(f"Error: {e}")
    print("Done")

asyncio.run(main())
