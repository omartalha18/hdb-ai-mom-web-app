import json
import tempfile
from pathlib import Path
from typing import Any, Dict

import streamlit as st
from openai import OpenAI

from mom_generator import fill_mom_template, suggested_filename
from prompts import GENERATE_JSON_PROMPT, MISSING_INFO_PROMPT, PM_INTAKE_PROMPT, SYSTEM_PROMPT

APP_TITLE = "HDB AI Minutes of Meeting Assistant"
APP_DIR = Path(__file__).parent
TEMPLATE_PATH = APP_DIR / "HDB_MoM_Template.docx"

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="📝",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .main .block-container {padding-top: 1.8rem;}
    .hdb-card {background:#f7faf5; border:1px solid #d9ead3; padding:16px; border-radius:12px;}
    .small-muted {color:#666; font-size:0.90rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title(APP_TITLE)
st.caption("A browser-based assistant for generating formal Minutes of Meeting using the official HDB MoM Word template.")

with st.sidebar:
    st.header("Settings")
    default_key = ""
    try:
        default_key = st.secrets.get("OPENAI_API_KEY", "")
    except Exception:
        default_key = ""

    api_key = st.text_input("OpenAI API Key", value=default_key, type="password")
    model = st.selectbox("Model", ["gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini"], index=0)
    st.divider()
    st.markdown("**Recommended flow**")
    st.markdown("1. Fill meeting fields.\n2. Paste rough notes.\n3. Click **Check Missing Information**.\n4. Complete missing data.\n5. Generate the Word file.")
    with st.expander("PM intake prompt used by the tool"):
        st.text(PM_INTAKE_PROMPT)


def build_pm_input() -> str:
    return f"""
Meeting Basic Details
- Project Name: {st.session_state.get('project_name', '')}
- Meeting Title: {st.session_state.get('meeting_title', '')}
- Document Reference: {st.session_state.get('document_ref', '')}
- Meeting Date: {st.session_state.get('meeting_date', '')}
- Meeting Time: {st.session_state.get('meeting_time', '')}
- Date & Time: {st.session_state.get('meeting_date', '')} | {st.session_state.get('meeting_time', '')}
- Location / Platform: {st.session_state.get('location_platform', '')}
- Meeting Moderator: {st.session_state.get('meeting_moderator', '')}
- Minutes Prepared By: {st.session_state.get('minutes_prepared_by', '')}
- Next Meeting Date: {st.session_state.get('next_meeting_date', '')}

Attendance
{st.session_state.get('attendance_notes', '')}

Agenda Items
{st.session_state.get('agenda_items', '')}

Meeting Notes / Transcript
{st.session_state.get('meeting_notes', '')}

Key Decisions
{st.session_state.get('key_decisions', '')}

Action Items
{st.session_state.get('action_items', '')}

Previous Meeting Follow-up
{st.session_state.get('previous_followup', '')}

Special Instructions
{st.session_state.get('special_instructions', '')}
"""


def get_client() -> OpenAI:
    if not api_key:
        st.error("Please add your OpenAI API key in the sidebar.")
        st.stop()
    return OpenAI(api_key=api_key)


def ask_ai(task_prompt: str, pm_input: str, json_mode: bool = False) -> str:
    kwargs: Dict[str, Any] = {}
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    response = get_client().chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{task_prompt}\n\nPM INPUT:\n{pm_input}"},
        ],
        temperature=0.2,
        **kwargs,
    )
    return response.choices[0].message.content or ""


def parse_json_response(raw_json: str) -> Dict[str, Any]:
    try:
        return json.loads(raw_json)
    except json.JSONDecodeError:
        start = raw_json.find("{")
        end = raw_json.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(raw_json[start:end + 1])
        raise


tab_form, tab_prompt, tab_help = st.tabs(["Create MoM", "Tool Prompt", "How to Deploy"])

with tab_form:
    st.subheader("1. Meeting Basic Details")
    c1, c2 = st.columns(2)
    with c1:
        st.text_input("Project Name", key="project_name")
        st.text_input("Meeting Title", key="meeting_title")
        st.text_input("Document Reference", placeholder="MoM-XXX", key="document_ref")
        st.text_input("Meeting Date", placeholder="DD Month YYYY", key="meeting_date")
        st.text_input("Meeting Time", placeholder="HH:MM – HH:MM", key="meeting_time")
    with c2:
        st.text_input("Location / Platform", placeholder="Meeting room / MS Teams", key="location_platform")
        st.text_input("Meeting Moderator", placeholder="Name, Designation", key="meeting_moderator")
        st.text_input("Minutes Prepared By", placeholder="Name, Designation", key="minutes_prepared_by")
        st.text_input("Next Meeting Date", placeholder="DD Month YYYY / To be confirmed", key="next_meeting_date")

    st.subheader("2. Attendance")
    st.text_area(
        "List all attendees",
        placeholder="Example:\nAhmed Ali | IT | Senior Developer | Present\nMona Hassan | Business | Product Owner | Present",
        height=120,
        key="attendance_notes",
    )

    st.subheader("3. Meeting Notes")
    st.text_area(
        "Paste rough notes, discussion points, or transcript",
        placeholder="Paste the PM notes here. The tool will convert them into formal banking language.",
        height=220,
        key="meeting_notes",
    )

    st.subheader("4. Optional Structured Inputs")
    c3, c4 = st.columns(2)
    with c3:
        st.text_area("Agenda Items", placeholder="Leave blank if the tool should extract from notes.", height=120, key="agenda_items")
        st.text_area("Key Decisions", placeholder="Write 'No formal decisions' if none were agreed.", height=120, key="key_decisions")
    with c4:
        st.text_area("Action Items", placeholder="Action | Owner | Due Date | Status", height=120, key="action_items")
        st.text_area("Previous Meeting Follow-up", placeholder="Yes/No and updates, if any.", height=120, key="previous_followup")

    st.subheader("5. Special Instructions")
    st.text_area("Anything to emphasize, exclude, or write in a specific way", height=90, key="special_instructions")

    left, middle, right = st.columns([1, 1, 1])
    with left:
        check_clicked = st.button("Check Missing Information", use_container_width=True)
    with middle:
        generate_clicked = st.button("Generate MoM Word File", type="primary", use_container_width=True)
    with right:
        st.download_button(
            "Download Blank Bank Template",
            data=TEMPLATE_PATH.read_bytes(),
            file_name="HDB_MoM_Template.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )

    if check_clicked:
        if not build_pm_input().strip():
            st.warning("Please enter the meeting notes or basic details first.")
        else:
            with st.spinner("Checking missing information..."):
                result = ask_ai(MISSING_INFO_PROMPT, build_pm_input())
            st.session_state["missing_info_result"] = result
            st.markdown(result)

    if generate_clicked:
        if not st.session_state.get("meeting_notes", "").strip():
            st.error("Please paste meeting notes before generating the MoM.")
        else:
            with st.spinner("Generating structured MoM content and filling the Word template..."):
                raw_json = ask_ai(GENERATE_JSON_PROMPT, build_pm_input(), json_mode=True)
                try:
                    data = parse_json_response(raw_json)
                except Exception:
                    st.error("The AI response was not valid JSON. Please click Generate again or simplify the notes.")
                    st.code(raw_json)
                    st.stop()

                with tempfile.NamedTemporaryFile(delete=False, suffix=".docx") as tmp:
                    output_path = tmp.name
                fill_mom_template(str(TEMPLATE_PATH), output_path, data)

            st.success("MoM generated successfully.")
            st.download_button(
                "Download Generated MoM Word File",
                data=Path(output_path).read_bytes(),
                file_name=suggested_filename(data),
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
            )
            with st.expander("Preview structured MoM data"):
                st.json(data)

    if "missing_info_result" in st.session_state and not check_clicked:
        with st.expander("Last missing information check"):
            st.markdown(st.session_state["missing_info_result"])

with tab_prompt:
    st.subheader("System prompt")
    st.text_area("", SYSTEM_PROMPT, height=520)
    st.subheader("PM intake prompt")
    st.text_area("", PM_INTAKE_PROMPT, height=360)

with tab_help:
    st.subheader("Local run")
    st.code("pip install -r requirements.txt\nstreamlit run app.py", language="bash")
    st.subheader("Streamlit Community Cloud / internal server deployment")
    st.markdown(
        """
        1. Upload this folder to a private GitHub repository.
        2. Go to Streamlit Community Cloud or your internal Streamlit server.
        3. Create a new app and select `app.py`.
        4. Add `OPENAI_API_KEY` in app secrets, or let users paste their own key in the sidebar.
        5. Share the app URL with PMs.
        """
    )
    st.subheader("Recommended secret format")
    st.code('OPENAI_API_KEY="sk-..."', language="toml")
