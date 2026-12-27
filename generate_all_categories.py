"""Write one resume per role category to output/ as PDF, HTML and LaTeX."""
from agent.categories import CATEGORY_CONFIGS
from agent.profile_manager import ProfileManager
from agent.renderer import ResumeRenderer
from agent.tailor_agent import TailorAgent


def generate_all() -> None:
    tailor, renderer = TailorAgent(ProfileManager()), ResumeRenderer()
    for category in CATEGORY_CONFIGS:
        fitted = tailor.auto_fit(tailor.tailor_resume(category=category))
        paths = renderer.save_outputs(f"Resume_{category}", fitted["resume"])
        print(f"{category:12} {paths['pdf']}")


if __name__ == "__main__":
    generate_all()
