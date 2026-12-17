"""Interactive ShopAssist command-line agent."""
import json
import os

import groq
from dotenv import load_dotenv

import tools

MODEL = "openai/gpt-oss-120b"
MAX_TOOL_ROUNDS = 8
SYSTEM_PROMPT = (
    "You are ShopAssist, a helpful customer-support assistant for ShopEase. "
    "Verify an order with its order ID and the customer's email using lookup_order "
    "before discussing order details or taking action. If the customer has not "
    "explained what they need, ask a clarifying question instead of taking action. "
    "For warranty questions, use check_warranty; file a claim only when requested "
    "and only report success when claim_warranty succeeds. Never invent order, "
    "product, policy, or action details."
)


def _groq_tools():
    return [
        {
            "type": "function",
            "function": {
                "name": schema["name"],
                "description": schema["description"],
                "parameters": schema["input_schema"],
            },
        }
        for schema in tools.TOOL_SCHEMAS
    ]


class ShopAssist:
    def __init__(self, client, model=MODEL):
        self.client = client
        self.model = model
        self.ticket_id = None
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def reply(self, text):
        self.messages.append({"role": "user", "content": text})

        for _ in range(MAX_TOOL_ROUNDS):
            response = self.client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                tools=_groq_tools(),
                tool_choice="auto",
                temperature=0.2,
                max_tokens=1024,
            )
            message = response.choices[0].message
            tool_calls = message.tool_calls or []

            if not tool_calls:
                answer = message.content or ""
                self.messages.append({"role": "assistant", "content": answer})
                return answer

            self.messages.append({
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in tool_calls
                ],
            })

            for call in tool_calls:
                name = call.function.name
                arguments = json.loads(call.function.arguments or "{}")
                result = tools.run_tool(name, arguments, ticket_id=self.ticket_id)

                if (
                    name == "lookup_order"
                    and self.ticket_id is None
                    and isinstance(result, dict)
                    and "error" not in result
                ):
                    ticket = tools.create_ticket(
                        message=text,
                        customer_id=result["customer_id"],
                        order_id=result["order_id"],
                    )
                    self.ticket_id = ticket["ticket_id"]
                    result = {**result, "ticket_id": self.ticket_id}

                self.messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result),
                })

        raise RuntimeError(
            f"Assistant exceeded the limit of {MAX_TOOL_ROUNDS} tool-call rounds."
        )


def main():
    load_dotenv()
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise SystemExit("GROQ_API_KEY is missing. Add it to .env or your environment.")

    assistant = ShopAssist(groq.Client(api_key=api_key))
    print("ShopAssist is ready. Type 'exit' to quit.")

    while True:
        try:
            text = input("You: ").strip()
        except EOFError:
            print()
            return

        if text.lower() in {"exit", "quit"}:
            return
        if text:
            print(f"ShopAssist: {assistant.reply(text)}")


if __name__ == "__main__":
    main()
