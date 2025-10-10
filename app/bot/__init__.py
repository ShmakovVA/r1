"""
Bot package - contains bot orchestration and browser automation
"""

from app.bot.automation import MeetBrowserAutomation
from app.bot.core import GoogleMeetBot

__all__ = ["GoogleMeetBot", "MeetBrowserAutomation"]
