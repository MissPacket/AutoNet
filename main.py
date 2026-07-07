from dotenv import load_dotenv
load_dotenv()

from intent_parser import parse_intent
from pipeline import run_pipeline


def run():
    print("=== Intent-Based Network Automation ===\n")
    user_input = input("Describe the network you want to deploy: ").strip()

    print("\nParsing intent...")
    intent = parse_intent(user_input)
    print(f"\nIntent confirmed: {intent.model_dump()}\n")

    for message in run_pipeline(intent):
        print(message)


if __name__ == "__main__":
    run()
