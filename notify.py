import streamlit as st


def flash(message: str):
    """Show a success message after the next rerun (so it survives st.rerun())."""
    st.session_state["_flash"] = message


def show_flash():
    msg = st.session_state.pop("_flash", None)
    if msg:
        st.success(msg)


def run_action(fn, *args, success: str) -> bool:
    """Run a repository call, report errors in the UI, refresh cached data on success."""
    try:
        fn(*args)
    except (ValueError, PermissionError) as e:
        st.error(str(e))
        return False
    except Exception:
        st.error("Something went wrong. Please try again, or contact the administrator.")
        return False
    st.cache_data.clear()
    flash(success)
    st.rerun()
    return True


def need_database(engine) -> bool:
    if engine is None:
        st.info("This feature needs a connected database. Demo mode is read-only.")
        return True
    return False
