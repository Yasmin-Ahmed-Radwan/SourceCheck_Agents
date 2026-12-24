from pathlib import Path
import argparse
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph


def load_notices(folder: Path) -> list[str]:
    return [
        path.read_text(encoding="utf-8").strip()
        for path in sorted(folder.glob("*.txt"))
    ]

def analyst(state: dict) -> dict:
    """Extract the submission format, deadline, and evidence from a notice."""
    notice_index = state.get("notice_index", 0)
    notice = state["notices"][notice_index]

    notice_label = notice.splitlines()[0].split("|", maxsplit=1)[0].strip()

    for line in notice.splitlines():
        _, marker, instructions = line.partition(", submit ")
        if not marker:
            continue

        submission, separator, deadline = instructions.rpartition(" by ")
        if separator and submission.strip() and deadline.rstrip(".").strip():
            return {
                "draft": {
                    "source": notice_label,
                    "submission": submission.strip(),
                    "deadline": deadline.rstrip(".").strip(),
                    "evidence": line,
                }
            }

    raise ValueError(f"No submission instruction found in {notice_label}.")
def reviewer(state: dict) -> dict:
    """Check the draft against the supplied notices."""
    draft = state["draft"]
    replacement_line = f"This notice replaces {draft['source']}."
    draft_details = (draft["submission"], draft["deadline"])

    for index, notice in enumerate(state["notices"]):
        lines = [line.strip() for line in notice.splitlines()]

        if replacement_line in lines:
            replacement_label = lines[0].split("|", maxsplit=1)[0].strip()
            return {
                "review_status": "revise",
                "feedback": (
                    f"{replacement_label} explicitly replaces {draft['source']}."
                ),
                "notice_index": index,
            }

    for index in range(len(state["notices"])):
        other_draft = analyst({
            "notices": state["notices"],
            "notice_index": index,
        })["draft"]
        other_details = (other_draft["submission"], other_draft["deadline"])

        if other_details != draft_details:
            reverse_replacement = (
                f"This notice replaces {other_draft['source']}."
            )
            selected_notice = state["notices"][state["notice_index"]]
            selected_lines = [
                line.strip() for line in selected_notice.splitlines()
            ]

            if reverse_replacement not in selected_lines:
                return {
                    "review_status": "conflict",
                    "feedback": "The notices disagree. Confirm with the TA.",
                }

    return {
        "review_status": "approved",
        "feedback": (
            f"The draft matches {draft['source']} and no unresolved conflict remains."
        ),
    }

class SourceCheckState(TypedDict, total=False):
    notices: list[str]
    notice_index: int
    draft: dict[str, str]
    review_status: str
    feedback: str
    revisions: int
    next_step: str


def supervisor(state: SourceCheckState) -> dict:
    status = state["review_status"]

    if status == "revise" and state["revisions"] < 1:
        print("[Supervisor] Revising once using the replacement notice.")
        return {
            "next_step": "analyst",
            "revisions": state["revisions"] + 1,
        }

    print(f"[Supervisor] Finishing with status: {status}.")
    return {"next_step": "finish"}


def build_graph(checkpointer):
    graph = StateGraph(SourceCheckState)

    graph.add_node("analyst", analyst)
    graph.add_node("reviewer", reviewer)
    graph.add_node("supervisor", supervisor)

    graph.add_edge(START, "analyst")
    graph.add_edge("analyst", "reviewer")
    graph.add_edge("reviewer", "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        lambda state: state["next_step"],
        {"analyst": "analyst", "finish": END},
    )

    return graph.compile(checkpointer=checkpointer)



def print_result(state: SourceCheckState) -> None:
    if state["review_status"] != "approved":
        print("\nChecklist needs confirmation")
        print(state["feedback"])
        return

    draft = state["draft"]
    print("\nVerified checklist")
    print(f"Submit: {draft['submission']}")
    print(f"Deadline: {draft['deadline']}")
    print(f"Source: {draft['source']}")
    print(f"Evidence: {draft['evidence']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check lab instructions.")
    parser.add_argument("--thread", default="demo")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    project_folder = Path(__file__).resolve().parent
    config = {"configurable": {"thread_id": args.thread}}
    checkpoint_path = project_folder / "sourcecheck.sqlite"

    with SqliteSaver.from_conn_string(str(checkpoint_path)) as saver:
        graph = build_graph(saver)
        saved_state = graph.get_state(config).values

        if args.resume:
            if not saved_state or saved_state.get("next_step") != "finish":
                parser.error("No finished run was found for this thread.")
            print(f"[Checkpoint] Restored thread {args.thread}.")
            print_result(saved_state)
            return

        if saved_state:
            parser.error("Thread already exists. Use a new --thread or --resume.")

        notices = load_notices(project_folder / "samples")
        if not notices:
            parser.error("No sample notices found.")

        initial_state = {
            "notices": notices,
            "notice_index": 0,
            "revisions": 0,
        }

        for update in graph.stream(
            initial_state, config=config, stream_mode="updates"
        ):
            if "analyst" in update:
                draft = update["analyst"]["draft"]
                print(
                    f"[Analyst] {draft['source']} → "
                    f"{draft['submission']} by {draft['deadline']}"
                )

            if "reviewer" in update:
                review = update["reviewer"]
                print(f"[Reviewer] {review['review_status']}: {review['feedback']}")

        final_state = graph.get_state(config).values
        print_result(final_state)
        print(f"[Checkpoint] Saved thread {args.thread}.")


if __name__ == "__main__":
    main()