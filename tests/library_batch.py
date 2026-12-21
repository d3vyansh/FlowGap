"""Separate synthetic library calls. The routes and labels are fixed independently of the clinic."""
import json
from pathlib import Path


ROUTES = {
    "renew": "renew books extend loan due date",
    "schedule": "branch opening hours weekend closing time",
    "reserve": "reserve study room booking library space",
}
REQUESTS = {
    "renew": [
        "Can I renew the book online?", "Please extend my loan another week",
        "The book is due tomorrow, can I renew it?", "Mujhe book renew karni hai",
        "Can I keep this novel longer?", "Push the due date on my books back",
    ],
    "schedule": [
        "What are the opening hours?", "Is the branch open on Sunday?",
        "What time do you close?", "I need the weekend opening hours",
        "When does the library shut tonight?", "What is the closing time this Saturday?",
    ],
    "reserve": [
        "Can we book a study room?", "I want to reserve a quiet room",
        "Need a study space for tomorrow", "Can you change my room booking?",
        "Study room reserve karna hai", "Is a meeting room available this week?",
    ],
    "lost_card": [
        "I lost my library card", "Replace a stolen card please", "My wallet with my card is missing",
        "Can you freeze a lost card?", "My library card got stolen", "How do I get a replacement pass?",
    ],
    "printing": [
        "How much does printing cost?", "Do you have a colour printer?",
        "Can I print a PDF from my phone?", "The printer is jammed again",
        "Is colour printing available?", "Do you offer photocopies?",
    ],
}


def make_batch(root):
    folder = root / "calls"
    folder.mkdir(parents=True)
    labels = {}
    for intent, examples in REQUESTS.items():
        for i, phrase in enumerate(examples):
            name = f"call_{len(labels):02d}"
            labels[name] = dict(intent=intent, is_gap=intent not in ROUTES)
            row = dict(transcript=f"CALLER: {phrase}\nAGENT: Let me check.",
                       ended_in_transfer=i in (1, 3))
            (folder / (name + ".json")).write_text(json.dumps(row), encoding="utf-8")
    (root / "truth.json").write_text(json.dumps(labels), encoding="utf-8")
    flow = dict(nodes=[dict(id=k, description=v, tools=[]) for k, v in ROUTES.items()])
    (root / "flow.yaml").write_text(json.dumps(flow), encoding="utf-8")


if __name__ == "__main__":
    import sys
    make_batch(Path(sys.argv[1]))
