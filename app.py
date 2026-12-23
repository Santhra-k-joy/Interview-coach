import os

import gradio as gr

from llm import TIME_OPTIONS
from models import InterviewConfig
from interview_manager import InterviewManager, format_report_markdown
from rate_limit import quota_progress, user_facing_error

EXPERIENCE_LEVELS = ["Entry-level", "Mid-level", "Senior", "Staff/Principal"]

CSS = """
.gradio-container {max-width: 960px !important; margin: 0 auto !important; padding: 24px !important;}
#hero {padding: 30px 32px; background: linear-gradient(125deg,#102a3a,#155e63); border-radius: 20px; color:#f5fbfa; margin-bottom: 12px;}
#hero h1 {color:#fff; font-size: clamp(28px, 5vw, 40px); letter-spacing:-1.6px; margin:0 0 8px;}
#hero p {color:#d7ece9; font-size:16px; margin:0; max-width:620px;}
#setup-card, #interview-card, #report-card {border:1px solid var(--border-color-primary); border-radius:20px; padding:24px; background:var(--background-fill-primary);}
#section-heading h2 {margin:0; font-size:24px; letter-spacing:-.5px;}
#question-counter {font-weight:700; color:var(--body-text-color);}
#timer-label {text-align:right; color:var(--body-text-color-subdued);}
#interview-chat {border-radius:14px; overflow:hidden;}
#report-content h2 {margin-top:24px; border-bottom:1px solid var(--border-color-primary); padding-bottom:8px;}
#report-content h3 {font-size:19px; margin-top:20px;}
#report-content pre {border-radius:10px;}
#status {color:var(--body-text-color-subdued);}
#footer-note {font-size:12px; color:var(--body-text-color-subdued); text-align:center; margin:12px 0;}
@media(max-width:600px) { .gradio-container {padding:12px!important;} #hero,#setup-card,#interview-card,#report-card {padding:16px;} }
"""


def timer_text(remaining):
    return f"Time remaining: **{remaining}s**" if remaining is not None else "Untimed interview"


def question_counter(manager):
    return f"Question **{len(manager.records) + 1} of {manager.config.num_questions}**"


async def start_interview(role, domain, level, num_questions, time_choice, progress=gr.Progress()):
    if not role.strip() or not domain.strip():
        raise gr.Error("Please fill in both the target role and the domain/topic.")
    config = InterviewConfig(role=role.strip(), domain=domain.strip(), experience_level=level,
                             num_questions=int(num_questions),
                             time_per_answer_seconds=TIME_OPTIONS[time_choice])
    manager = InterviewManager(config)
    token = quota_progress.set(lambda message: progress((0, None), desc=message))
    try:
        first_question = await manager.start()
    except Exception as error:
        message = user_facing_error(error)
        if message is None:
            raise
        return (*[gr.update() for _ in range(10)], message)
    finally:
        quota_progress.reset(token)
    remaining = config.time_per_answer_seconds
    return (manager, [{"role": "assistant", "content": first_question}], remaining,
            gr.update(visible=False), gr.update(visible=True), gr.update(visible=False),
            "", timer_text(remaining), gr.update(active=remaining is not None), question_counter(manager), "")


async def advance(manager, chat, answer, progress=gr.Progress()):
    if manager is None:
        return (*[gr.update() for _ in range(10)], "Start a new interview first.")
    token = quota_progress.set(lambda message: progress((0, None), desc=message))
    submitted_answer = (manager.pending_record.answer if manager.pending_record else
                        manager.records[-1].answer if len(manager.records) >= manager.config.num_questions else answer)
    try:
        next_question, finished, nudge = await manager.submit_answer(answer or "")
        updated_chat = chat + [{"role": "user", "content": submitted_answer or "(no answer)"}]
        if finished:
            report = await manager.build_report()
            report_markdown = format_report_markdown(report, manager.records)
            # Keep the existing optional Telegram notification.
            await manager.notify(report_markdown)
            return (manager, updated_chat, "", gr.update(visible=False), gr.update(visible=True),
                    report_markdown, "", None, gr.update(active=False), "Interview complete", "")
        remaining = manager.config.time_per_answer_seconds
        updated_chat.append({"role": "assistant", "content": nudge or next_question})
        return (manager, updated_chat, "", gr.update(visible=True), gr.update(visible=False),
                "", timer_text(remaining), remaining, gr.update(active=remaining is not None), question_counter(manager), "")
    except Exception as error:
        message = user_facing_error(error)
        if message is None:
            raise
        # Preserve session and submitted text so the user can resume the same question.
        return (manager, chat, submitted_answer, gr.update(), gr.update(), gr.update(),
                gr.update(), gr.update(), gr.update(), gr.update(), message)
    finally:
        quota_progress.reset(token)


def tick(remaining):
    if remaining is None:
        return gr.update(), None, gr.update(active=False)
    remaining -= 1
    if remaining <= 0:
        return "**Time's up!** Submit whenever you're ready.", 0, gr.update(active=False)
    return timer_text(remaining), remaining, gr.update()


def reset_interview():
    return (None, [], None, gr.update(visible=True), gr.update(visible=False), gr.update(visible=False),
            "", "", gr.update(active=False), "", "", "")


with gr.Blocks(title="Mock Interview Coach") as ui:
    gr.HTML('<section id="hero"><h1>Mock Interview Coach</h1><p>Practice a realistic interview, get personalized feedback, and explore example answers to every question.</p></section>')
    manager_state = gr.State(None)
    remaining_state = gr.State(None)
    status = gr.Markdown("", elem_id="status")

    with gr.Group(visible=True, elem_id="setup-card") as setup_group:
        gr.Markdown("## Set up your interview", elem_id="section-heading")
        with gr.Row():
            role_box = gr.Textbox(label="Target role", placeholder="e.g. Senior Data Engineer")
            domain_box = gr.Textbox(label="Domain or topic", placeholder="e.g. Spark, SQL, behavioral, system design")
        with gr.Row():
            level_dd = gr.Dropdown(EXPERIENCE_LEVELS, value="Mid-level", label="Experience level")
            num_questions_slider = gr.Slider(3, 6, value=3, step=1, label="Number of questions")
            time_dd = gr.Dropdown(list(TIME_OPTIONS.keys()), value="Untimed", label="Time per answer")
        start_btn = gr.Button("Start interview", variant="primary", size="lg")

    with gr.Group(visible=False, elem_id="interview-card") as interview_group:
        with gr.Row():
            counter = gr.Markdown("", elem_id="question-counter")
            timer_label = gr.Markdown("", elem_id="timer-label")
        chatbot = gr.Chatbot(label="Interview", height=380, elem_id="interview-chat")
        answer_box = gr.Textbox(label="Your answer", placeholder="Explain your reasoning, or type I don't know to move on.", lines=4)
        submit_btn = gr.Button("Submit answer", variant="primary", size="lg")
        timer = gr.Timer(1, active=False)

    with gr.Group(visible=False, elem_id="report-card") as report_group:
        report_md = gr.Markdown(elem_id="report-content")
        restart_btn = gr.Button("Practice another interview", variant="primary", size="lg")
    gr.Markdown("Powered by Gemini · Requests may queue briefly when the free AI capacity is busy.", elem_id="footer-note")

    start_outputs = [manager_state, chatbot, remaining_state, setup_group, interview_group, report_group,
                     report_md, timer_label, timer, counter, status]
    start_btn.click(start_interview, inputs=[role_box, domain_box, level_dd, num_questions_slider, time_dd],
                    outputs=start_outputs, concurrency_id="interview", concurrency_limit=3, trigger_mode="once")
    advance_outputs = [manager_state, chatbot, answer_box, interview_group, report_group, report_md,
                       timer_label, remaining_state, timer, counter, status]
    submit_btn.click(advance, inputs=[manager_state, chatbot, answer_box], outputs=advance_outputs,
                     concurrency_id="interview", concurrency_limit=3, trigger_mode="once")
    restart_btn.click(reset_interview, outputs=[*start_outputs, answer_box])
    timer.tick(tick, inputs=[remaining_state], outputs=[timer_label, remaining_state, timer])

if __name__ == "__main__":
    port = os.getenv("PORT")
    ui.queue(max_size=30).launch(
        server_name="0.0.0.0" if port else None,
        server_port=int(port) if port else None,
        inbrowser=not bool(port),
        theme=gr.themes.Soft(primary_hue="teal", neutral_hue="slate"),
        css=CSS,
    )
