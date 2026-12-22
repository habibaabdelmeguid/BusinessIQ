import os

from dotenv import load_dotenv

from agents.business_agent import BusinessAgent


def main() -> None:
    load_dotenv()
    agent = BusinessAgent(
        db_path=os.getenv("DATABASE_PATH", "data/processed/businessiq.sqlite"),
    )
    history = []
    print("BusinessIQ terminal agent")
    print("Type 'exit' to quit or 'clear' to reset conversation context.")

    while True:
        question = input("\nYou: ").strip()
        if not question:
            continue
        if question.lower() == "exit":
            break
        if question.lower() == "clear":
            history = []
            print("Conversation cleared.")
            continue

        result = agent.ask(question, history)
        print(f"\nBusinessIQ: {result['answer']}")
        print("\nTool trace:")
        for item in result["trace"]:
            if item["type"] == "tool":
                print(
                    f"- {item['name']} | {item['elapsed_ms']} ms "
                    f"| arguments={item['arguments']} "
                    f"| error={item['error']}"
                )
        history = result["messages"]


if __name__ == "__main__":
    main()
