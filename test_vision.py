import asyncio, sys, mimetypes, json
from dotenv import load_dotenv
load_dotenv()
from pydantic_ai import BinaryContent
from pydantic_ai.exceptions import UserError

from calories._agent_base import MODEL_GEMINI_FLASH_LITE, make_agent
from calories.process_image.models import ProcessImageResponse
from calories.process_image.service import _INSTRUCTIONS


async def main():
    path = sys.argv[1]
    content_type, _ = mimetypes.guess_type(path)
    if not content_type:
        content_type = "image/png"
    with open(path, "rb") as f:
        image_bytes = f.read()

    agent = make_agent(MODEL_GEMINI_FLASH_LITE, output_type=ProcessImageResponse, name="test", retries=0)
    binary = BinaryContent(data=image_bytes, media_type=content_type)
    result = await agent.run([binary, "Analyse this food image."], instructions=_INSTRUCTIONS)
    print(json.dumps(result.output.model_dump(), indent=2))


asyncio.run(main())
