import os
import re
import json
import time
import shutil
import socket
import webbrowser
import subprocess
import threading
from datetime import datetime
from pathlib import Path

import speech_recognition as sr
import pyttsx3
import keyboard
import psutil

from openai import OpenAI

# ------------------ OPTIONAL IMPORTS ------------------

PYAUDIO_OK = True

try:
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    from ctypes import cast, POINTER
    from comtypes import CLSCTX_ALL
    PYCAW_OK = True
except Exception:
    PYCAW_OK = False

try:
    import pyperclip
    PYPERCLIP_OK = True
except Exception:
    PYPERCLIP_OK = False

try:
    import requests
    REQUESTS_OK = True
except Exception:
    REQUESTS_OK = False

try:
    import speedtest
    SPEEDTEST_OK = True
except Exception:
    SPEEDTEST_OK = False

try:
    import pytesseract
    from PIL import ImageGrab
    OCR_OK = True
except Exception:
    OCR_OK = False

# ------------------ CONFIGURATION ------------------

# Put your new OpenRouter key here
API_KEY = ""

client = OpenAI(
    base_url="",
    api_key=API_KEY
)

IS_WINDOWS = os.name == "nt"
typing_mode = False
stop_speech = False
assistant_running = True
reminders = []

# Common websites
WEBSITE_MAP = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "facebook": "https://www.facebook.com",
    "instagram": "https://www.instagram.com",
    "spotify": "https://open.spotify.com",
    "linkedin": "https://www.linkedin.com",
    "amazon": "https://www.amazon.in",
    "chatgpt": "https://chat.openai.com",
    "openrouter": "https://openrouter.ai",
    "github": "https://github.com",
    "whatsapp": "https://web.whatsapp.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "netflix": "https://www.netflix.com",
    "hotstar": "https://www.hotstar.com/in",
    "wikipedia": "https://www.wikipedia.org",
}

# App commands
APP_COMMANDS = {
    "calculator": "calc",
    "notepad": "notepad",
    "file explorer": "explorer",
    "explorer": "explorer",
    "word": "winword",
    "microsoft word": "winword",
    "spotify": "spotify",
    "visual studio code": "code",
    "vscode": "code",
}

# ------------------ TEXT TO SPEECH ------------------

engine = pyttsx3.init()
engine.setProperty("rate", 170)
engine.setProperty("volume", 1.0)

def _speak_worker(text: str):
    global stop_speech
    try:
        engine.stop()
    except Exception:
        pass

    # split into chunks so "stop" can interrupt long speech
    chunks = re.split(r'(?<=[.!?])\s+|\n+', str(text))
    for chunk in chunks:
        if stop_speech:
            break
        if chunk.strip():
            engine.say(chunk.strip())
            engine.runAndWait()

def speak(text):
    try:
        engine.stop()
        engine.say(text)
        engine.runAndWait()
    except RuntimeError:
        pass

def stop_voice():
    global stop_speech
    stop_speech = True
    try:
        engine.stop()
    except Exception:
        pass

# ------------------ AI ------------------

def ai_available():
    return API_KEY and API_KEY != "Add your API key"

def ask_ai(prompt: str, system_prompt: str = "You are a helpful desktop voice assistant. Keep answers short and clear."):
    if not ai_available():
        speak("AI key is not configured.")
        return

    try:
        print("Sending to AI:", prompt)
        completion = client.chat.completions.create(
            model="deepseek/deepseek-chat",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt}
            ]
        )
        answer = completion.choices[0].message.content.strip()
        print("AI:", answer)
        speak(answer)
    except Exception as e:
        print("AI Error:", e)
        speak("AI service is not available right now.")

def open_website_ai(command: str):
    if not ai_available():
        speak("AI key is not configured.")
        return

    try:
        completion = client.chat.completions.create(
            model="deepseek/deepseek-chat",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Return only the official website URL for the platform or service the user wants to open. "
                        "Return only a valid URL, nothing else."
                    )
                },
                {"role": "user", "content": command}
            ]
        )
        url = completion.choices[0].message.content.strip()
        print("Resolved URL:", url)

        if not url.startswith("http"):
            url = "https://" + url

        webbrowser.open(url)
        speak("Opening it now.")
    except Exception as e:
        print("Open website AI error:", e)
        speak("I could not find that website.")

# ------------------ SPEECH RECOGNITION ------------------

def take_command():
    recognizer = sr.Recognizer()
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = 0.8

    with sr.Microphone() as source:
        print("\nInitializing microphone...")
        recognizer.adjust_for_ambient_noise(source, duration=1.5)
        print("Listening...")

        try:
            audio = recognizer.listen(source, timeout=6, phrase_time_limit=8)
            print("Recognizing...")
            query = recognizer.recognize_google(audio, language="en-IN")
            query = query.lower().strip()
            print("User said:", query)
            return query
        except sr.WaitTimeoutError:
            print("Speech Error: listening timed out")
            return ""
        except sr.UnknownValueError:
            print("Speech Error: could not understand")
            return ""
        except sr.RequestError as e:
            print("Speech Service Error:", e)
            return ""
        except Exception as e:
            print("Speech Error:", e)
            return ""

# ------------------ HELPERS ------------------

def open_app(app_name: str):
    try:
        os.startfile(APP_COMMANDS[app_name])
        speak(f"Opening {app_name}")
    except Exception as e:
        print("Open app error:", e)
        speak(f"I could not open {app_name}")

def open_site(name: str):
    url = WEBSITE_MAP.get(name)
    if url:
        webbrowser.open(url)
        speak(f"Opening {name}")
    else:
        open_website_ai(f"open {name}")

def battery_status():
    battery = psutil.sensors_battery()
    if not battery:
        speak("Battery information is not available.")
        return

    percent = battery.percent
    if battery.power_plugged:
        speak(f"Battery is {percent} percent and charging.")
    else:
        speak(f"Battery is {percent} percent.")

def enable_power_saver():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system("powercfg /setactive a1841308-3541-4fab-bc81-f71556f20b4a")
    speak("Power saver enabled.")

def sleep_system():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    speak("Putting the system to sleep.")
    os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")

def logout_user():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    speak("Logging out.")
    os.system("shutdown /l")

def switch_user():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    speak("Switching user.")
    os.system("tsdiscon")

def cancel_shutdown():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    speak("Cancelling shutdown.")
    os.system("shutdown /a")

def shutdown_pc():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    speak("Shutting down the system.")
    os.system("shutdown /s /t 1")

def restart_pc():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    speak("Restarting the system.")
    os.system("shutdown /r /t 1")

def wifi_on():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system('netsh interface set interface "Wi-Fi" admin=enabled')
    speak("WiFi turned on.")

def wifi_off():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system('netsh interface set interface "Wi-Fi" admin=disabled')
    speak("WiFi turned off.")

def disconnect_network():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system("netsh wlan disconnect")
    speak("Network disconnected.")

def unmute_system():
    keyboard.press_and_release("volume mute")
    speak("System sound toggled.")

def play_music():
    keyboard.press_and_release("play/pause media")
    speak("Toggling media playback.")

def pause_music():
    keyboard.press_and_release("play/pause media")
    speak("Pausing media.")

def increase_volume():
    keyboard.press_and_release("volume up")
    speak("Volume increased.")

def decrease_volume():
    keyboard.press_and_release("volume down")
    speak("Volume decreased.")

def mute_volume():
    keyboard.press_and_release("volume mute")
    speak("Volume muted.")

def max_volume():
    if PYCAW_OK:
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            volume.SetMasterVolumeLevelScalar(1.0, None)
            speak("Volume set to maximum.")
            return
        except Exception as e:
            print("Max volume error:", e)
    speak("Maximum volume feature needs pycaw.")

def set_volume_percent(query: str):
    match = re.search(r'(\d+)', query)
    if not match:
        speak("Please tell me a number between zero and one hundred.")
        return

    percent = int(match.group(1))
    if not (0 <= percent <= 100):
        speak("Volume must be between zero and one hundred.")
        return

    if PYCAW_OK:
        try:
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            volume = cast(interface, POINTER(IAudioEndpointVolume))
            volume.SetMasterVolumeLevelScalar(percent / 100.0, None)
            speak(f"Volume set to {percent} percent.")
            return
        except Exception as e:
            print("Set volume error:", e)

    speak("Volume percentage feature needs pycaw.")

def take_screenshot():
    keyboard.press_and_release("windows + shift + s")
    speak("Screenshot tool opened.")

def start_screen_recording():
    keyboard.press_and_release("windows + alt + r")
    speak("Screen recording command sent.")

def minimize_all_windows():
    keyboard.press_and_release("windows + d")
    speak("All windows minimized.")

def switch_window():
    keyboard.press_and_release("alt + tab")
    speak("Switching window.")

def close_current_window():
    keyboard.press_and_release("alt + f4")
    speak("Closing current window.")

def minimize_current_window():
    keyboard.press_and_release("windows + down")
    speak("Minimizing current window.")

def maximize_current_window():
    keyboard.press_and_release("windows + up")
    speak("Maximizing current window.")

def move_window_left():
    keyboard.press_and_release("windows + left")
    speak("Moving window left.")

def move_window_right():
    keyboard.press_and_release("windows + right")
    speak("Moving window right.")

def rotate_screen_left():
    keyboard.press_and_release("ctrl + alt + left")
    speak("Rotating screen left.")

def rotate_screen_right():
    keyboard.press_and_release("ctrl + alt + right")
    speak("Rotating screen right.")

def scroll_up():
    keyboard.press_and_release("page up")
    speak("Scrolling up.")

def scroll_down():
    keyboard.press_and_release("page down")
    speak("Scrolling down.")

def zoom_in():
    keyboard.press_and_release("ctrl + =")
    speak("Zooming in.")

def zoom_out():
    keyboard.press_and_release("ctrl + -")
    speak("Zooming out.")

def switch_dark_mode():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system(r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" /v AppsUseLightTheme /t REG_DWORD /d 0 /f')
    os.system(r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" /v SystemUsesLightTheme /t REG_DWORD /d 0 /f')
    speak("Switched to dark mode.")

def switch_light_mode():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system(r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" /v AppsUseLightTheme /t REG_DWORD /d 1 /f')
    os.system(r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" /v SystemUsesLightTheme /t REG_DWORD /d 1 /f')
    speak("Switched to light mode.")

def tell_time():
    speak(f"The current time is {datetime.now().strftime('%I:%M %p')}.")

def tell_date():
    speak(f"Today's date is {datetime.now().strftime('%B %d, %Y')}.")

def lock_system():
    keyboard.press_and_release("windows + l")
    speak("Locking the system.")

def enable_firewall():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    os.system("netsh advfirewall set allprofiles state on")
    speak("Firewall enabled.")

def show_ip_address():
    try:
        local_ip = socket.gethostbyname(socket.gethostname())
        if REQUESTS_OK:
            public_ip = requests.get("https://api.ipify.org", timeout=5).text.strip()
            speak(f"Local IP is {local_ip}. Public IP is {public_ip}.")
        else:
            speak(f"Local IP is {local_ip}.")
    except Exception as e:
        print("IP error:", e)
        speak("I could not fetch the IP address.")

def check_internet_speed():
    if not SPEEDTEST_OK:
        speak("Internet speed check needs the speedtest module installed.")
        return
    try:
        speak("Checking internet speed. Please wait.")
        st = speedtest.Speedtest()
        download = round(st.download() / 1_000_000, 2)
        upload = round(st.upload() / 1_000_000, 2)
        speak(f"Download speed is {download} megabits per second and upload speed is {upload} megabits per second.")
    except Exception as e:
        print("Speed test error:", e)
        speak("I could not check the internet speed.")

def disable_camera():
    speak("Disabling camera usually needs device-specific setup or admin PowerShell script.")

def clear_browser_history():
    speak("Clearing browser history depends on the browser and needs browser-specific automation.")

def start_antivirus_scan():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    try:
        subprocess.Popen(
            [r"C:\Program Files\Windows Defender\MpCmdRun.exe", "-Scan", "-ScanType", "1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        speak("Quick antivirus scan started.")
    except Exception as e:
        print("Antivirus scan error:", e)
        speak("I could not start antivirus scan.")

def start_typing_mode():
    global typing_mode
    typing_mode = True
    speak("Typing mode started.")

def stop_typing_mode():
    global typing_mode
    typing_mode = False
    speak("Typing mode stopped.")

def create_folder(query: str):
    match = re.search(r'create folder(?: named)? (.+)', query)
    if not match:
        speak("Please say the folder name.")
        return

    folder_name = match.group(1).strip()
    path = Path.home() / folder_name
    try:
        path.mkdir(parents=True, exist_ok=True)
        speak(f"Folder {folder_name} created in your home directory.")
    except Exception as e:
        print("Create folder error:", e)
        speak("I could not create the folder.")

def delete_file(query: str):
    match = re.search(r'delete file (.+)', query)
    if not match:
        speak("Please say the file path.")
        return
    file_path = Path(match.group(1).strip().strip('"'))
    try:
        if file_path.exists() and file_path.is_file():
            file_path.unlink()
            speak("File deleted.")
        else:
            speak("File not found.")
    except Exception as e:
        print("Delete file error:", e)
        speak("I could not delete the file.")

def rename_file(query: str):
    match = re.search(r'rename file (.+) to (.+)', query)
    if not match:
        speak("Please say rename file old path to new path.")
        return
    old_path = Path(match.group(1).strip().strip('"'))
    new_path = Path(match.group(2).strip().strip('"'))
    try:
        old_path.rename(new_path)
        speak("File renamed.")
    except Exception as e:
        print("Rename file error:", e)
        speak("I could not rename the file.")

def move_file(query: str):
    match = re.search(r'move file (.+) to (.+)', query)
    if not match:
        speak("Please say move file source to destination.")
        return
    src = Path(match.group(1).strip().strip('"'))
    dst = Path(match.group(2).strip().strip('"'))
    try:
        shutil.move(str(src), str(dst))
        speak("File moved.")
    except Exception as e:
        print("Move file error:", e)
        speak("I could not move the file.")

def search_file(query: str):
    match = re.search(r'search file (.+)', query)
    if not match:
        speak("Please say the file name.")
        return
    filename = match.group(1).strip()
    home = Path.home()

    try:
        for root, dirs, files in os.walk(home):
            if filename in files:
                found = Path(root) / filename
                speak(f"File found at {found}")
                return
        speak("File not found.")
    except Exception as e:
        print("Search file error:", e)
        speak("I could not search for the file.")

def open_recent_files():
    if not IS_WINDOWS:
        speak("This feature is only available on Windows.")
        return
    recent_path = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Recent")
    try:
        os.startfile(recent_path)
        speak("Opening recent files.")
    except Exception as e:
        print("Recent files error:", e)
        speak("I could not open recent files.")

def google_search(query: str):
    search_term = query.replace("google search", "").replace("search", "").strip()
    if not search_term:
        speak("What do you want to search?")
        return
    speak(f"Searching Google for {search_term}.")
    webbrowser.open(f"https://www.google.com/search?q={search_term}")

def summarize_text(query: str):
    text = query.replace("summarize text", "").replace("summarize", "").strip()
    if not text:
        speak("Please provide text to summarize.")
        return
    ask_ai(text, "Summarize the user's text in simple and short English.")

def explain_code(query: str):
    text = query.replace("explain code", "").strip()
    if not text:
        speak("Please provide code or code description.")
        return
    ask_ai(text, "Explain the given code simply in short English.")

def translate_text(query: str):
    match = re.search(r'translate (.+) to (.+)', query)
    if not match:
        speak("Please say translate something to a language.")
        return
    text = match.group(1).strip()
    language = match.group(2).strip()
    ask_ai(f"Translate this to {language}: {text}", "You are a translator. Return only the translation.")

def read_page_ocr():
    if not OCR_OK:
        speak("OCR needs pytesseract and pillow installed.")
        return
    try:
        speak("Capturing screen for OCR.")
        img = ImageGrab.grab()
        text = pytesseract.image_to_string(img)
        if text.strip():
            speak(text[:500])
        else:
            speak("No readable text found on screen.")
    except Exception as e:
        print("OCR error:", e)
        speak("I could not read the screen.")

def good_morning_greeting():
    greeting = "Good morning. "
    if REQUESTS_OK:
        try:
            weather = requests.get("https://wttr.in/?format=3", timeout=5).text.strip()
            speak(greeting + weather)
            return
        except Exception:
            pass
    speak(greeting + "I hope you have a great day.")

def check_schedule():
    speak("Schedule integration is not connected. Opening Google Calendar.")
    webbrowser.open("https://calendar.google.com")

def set_reminder(query: str):
    # example: set reminder in 5 minutes to drink water
    match = re.search(r'set reminder in (\d+) (second|seconds|minute|minutes|hour|hours) to (.+)', query)
    if not match:
        speak("Please say, set reminder in five minutes to something.")
        return

    value = int(match.group(1))
    unit = match.group(2)
    message = match.group(3).strip()

    seconds = value
    if "minute" in unit:
        seconds = value * 60
    elif "hour" in unit:
        seconds = value * 3600

    def reminder_worker(delay, msg):
        time.sleep(delay)
        speak(f"Reminder: {msg}")

    threading.Thread(target=reminder_worker, args=(seconds, message), daemon=True).start()
    speak(f"Reminder set for {value} {unit}.")

# ------------------ MAIN ------------------

def handle_typing_mode(query: str):
    if query == "stop typing mode":
        stop_typing_mode()
        return True

    if query == "new line":
        keyboard.press_and_release("enter")
        return True

    if query == "delete last word":
        keyboard.press_and_release("ctrl+backspace")
        return True

    if query == "select all":
        keyboard.press_and_release("ctrl+a")
        return True

    if query == "copy":
        keyboard.press_and_release("ctrl+c")
        return True

    if query == "paste":
        keyboard.press_and_release("ctrl+v")
        return True

    if query == "cut":
        keyboard.press_and_release("ctrl+x")
        return True

    # type the recognized speech
    keyboard.write(query + " ")
    return True

def main():
    global assistant_running, typing_mode

    speak("Hello I am your voice assistant. How can I help you?")

    while assistant_running:
        query = take_command()

        if not query:
            continue

        # stop speech immediately
        if query in ["stop", "stop speaking", "wait", "shut up", "be quiet"]:
            stop_voice()
            print("Speech stopped.")
            continue

        # typing mode has priority
        if typing_mode:
            if handle_typing_mode(query):
                continue

        # ------------------ SYSTEM & POWER MANAGEMENT ------------------
        if "check battery status" in query or "battery status" in query or query == "battery":
            battery_status()

        elif "enable power saver" in query:
            enable_power_saver()

        elif "sleep system" in query or query == "sleep":
            sleep_system()

        elif "log out user" in query or "log out" in query:
            logout_user()

        elif "switch user" in query:
            switch_user()

        elif "cancel shutdown" in query:
            cancel_shutdown()

        elif query == "shutdown" or "shutdown computer" in query:
            shutdown_pc()
            break

        elif query == "restart" or "restart computer" in query:
            restart_pc()
            break

        # ------------------ NETWORK CONTROL ------------------
        elif "turn on wifi" in query:
            wifi_on()

        elif "turn off wifi" in query:
            wifi_off()

        elif "check internet speed" in query:
            check_internet_speed()

        elif "show ip address" in query or "what is my ip address" in query:
            show_ip_address()

        elif "connect to hotspot" in query:
            speak("Hotspot connection needs your hotspot name and password setup.")

        elif "disconnect network" in query:
            disconnect_network()

        # ------------------ APPLICATION CONTROL ------------------
        elif "open calculator" in query:
            open_app("calculator")

        elif "open notepad" in query:
            open_app("notepad")

        elif "open chrome" in query:
            open_site("google")

        elif "open microsoft word" in query or "open word" in query:
            open_app("word")

        elif "open file explorer" in query:
            open_app("file explorer")

        elif "open spotify" in query:
            open_site("spotify")

        elif "open visual studio code" in query or "open vscode" in query:
            open_app("vscode")

        # ------------------ WEB COMMANDS ------------------
        elif "open google" in query:
            open_site("google")

        elif "open youtube" in query:
            open_site("youtube")

        elif "open gmail" in query:
            open_site("gmail")

        elif "open facebook" in query:
            open_site("facebook")

        elif "open instagram" in query:
            open_site("instagram")

        elif query.startswith("open "):
            target = query.replace("open", "", 1).strip()
            if target in WEBSITE_MAP:
                open_site(target)
            elif target in APP_COMMANDS:
                open_app(target)
            else:
                # try generic website open
                open_website_ai(query)

        elif "google search" in query or query.startswith("search "):
            google_search(query)

        # ------------------ AUDIO CONTROL ------------------
        elif "play music" in query:
            play_music()

        elif "pause music" in query:
            pause_music()

        elif "increase volume" in query:
            increase_volume()

        elif "decrease volume" in query:
            decrease_volume()

        elif "mute volume" in query:
            mute_volume()

        elif "unmute system" in query:
            unmute_system()

        elif "max volume" in query:
            max_volume()

        elif "set volume to" in query:
            set_volume_percent(query)

        elif "mute microphone" in query:
            speak("Mute microphone needs device-specific setup.")

        elif "switch audio device" in query:
            speak("Switch audio device needs extra system setup.")

        # ------------------ DISPLAY & WINDOW CONTROL ------------------
        elif "take screenshot" in query:
            take_screenshot()

        elif "start screen recording" in query:
            start_screen_recording()

        elif "minimize all windows" in query:
            minimize_all_windows()

        elif "switch window" in query:
            switch_window()

        elif "close current window" in query or "close window" in query:
            close_current_window()

        elif "minimize current window" in query:
            minimize_current_window()

        elif "maximize current window" in query:
            maximize_current_window()

        elif "move window left" in query:
            move_window_left()

        elif "move window right" in query:
            move_window_right()

        elif "rotate screen left" in query:
            rotate_screen_left()

        elif "rotate screen right" in query:
            rotate_screen_right()

        elif "scroll up" in query:
            scroll_up()

        elif "scroll down" in query:
            scroll_down()

        elif "zoom in" in query:
            zoom_in()

        elif "zoom out" in query:
            zoom_out()

        elif "change screen resolution" in query:
            speak("Changing screen resolution needs device-specific setup.")

        # ------------------ THEME CONTROL ------------------
        elif "switch to dark mode" in query:
            switch_dark_mode()

        elif "switch to light mode" in query:
            switch_light_mode()

        # ------------------ TIME & DATE ------------------
        elif "current time" in query or query == "time" or "tell current time" in query:
            tell_time()

        elif "current date" in query or query == "date" or "tell current date" in query:
            tell_date()

        # ------------------ SECURITY & PRIVACY ------------------
        elif "lock system" in query:
            lock_system()

        elif "enable firewall" in query:
            enable_firewall()

        elif "disable camera" in query:
            disable_camera()

        elif "clear browser history" in query:
            clear_browser_history()

        elif "start antivirus scan" in query:
            start_antivirus_scan()

        # ------------------ FILE SYSTEM ------------------
        elif "create folder" in query:
            create_folder(query)

        elif "delete file" in query:
            delete_file(query)

        elif "rename file" in query:
            rename_file(query)

        elif "move file" in query:
            move_file(query)

        elif "search file" in query:
            search_file(query)

        elif "open recent files" in query:
            open_recent_files()

        # ------------------ TYPING MODE ------------------
        elif "start typing mode" in query:
            start_typing_mode()

        elif "stop typing mode" in query:
            stop_typing_mode()

        elif query == "new line":
            keyboard.press_and_release("enter")

        elif query == "delete last word":
            keyboard.press_and_release("ctrl+backspace")

        elif query == "select all":
            keyboard.press_and_release("ctrl+a")

        elif query == "copy":
            keyboard.press_and_release("ctrl+c")

        elif query == "paste":
            keyboard.press_and_release("ctrl+v")

        # ------------------ AI SMART FEATURES ------------------
        elif query.startswith("summarize ") or "summarize text" in query:
            summarize_text(query)

        elif query.startswith("explain code"):
            explain_code(query)

        elif query.startswith("translate "):
            translate_text(query)

        elif "read page" in query or "ocr" in query:
            read_page_ocr()

        elif "good morning" in query:
            good_morning_greeting()

        elif "check schedule" in query:
            check_schedule()

        elif "set reminder" in query:
            set_reminder(query)

        # ------------------ ASSISTANT CONTROL ------------------
        elif "exit" in query or "stop assistant" in query or query == "exit" or query == "quit":
            speak("Goodbye.")
            stop_voice()
            time.sleep(1)
            break

        # ------------------ AI FALLBACK ------------------
        else:
            ask_ai(query)

# ------------------ RUN ------------------

if __name__ == "__main__":
    main()