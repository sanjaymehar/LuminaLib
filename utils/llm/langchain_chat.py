from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from utils.llm.base import ChatLLMService


class LangChainChatService(ChatLLMService):
    def __init__(self, model: BaseChatModel) -> None:
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "{system}"),
                ("human", "{user}"),
            ]
        )
        self._chain = prompt | model | StrOutputParser()

    async def complete(self, system: str, user: str) -> str:
        out = await self._chain.ainvoke({"system": system, "user": user})
        return str(out).strip()
