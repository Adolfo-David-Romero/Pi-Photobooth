import os
import sys
import threading
from datetime import datetime
from pathlib import Path

import qrcode
from PIL import Image
from filters import apply_filter
from google_drive import upload_photo
from libcamera import controls
from picamera2 import Picamera2
from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont, QImage, QPixmap, QPainter
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

# ----------------------------------
# Configuration
# ----------------------------------

BASE_DIR = Path(__file__).resolve().parent
WALLPAPER_PATH = os.path.join(BASE_DIR, "assets", "wallpaper.jpg")
SECONDARY_WALLPAPER_PATH = os.path.join(BASE_DIR, "assets", "wallpaper2.jpg")
PHOTO_DIRECTORY = BASE_DIR / "photos"
GALLERY_URL = "https://big-dave-s-y2-k-party-website.vercel.app/"

PREVIEW_WIDTH = 1280
PREVIEW_HEIGHT = 720
PREVIEW_INTERVAL_MS = 100
COUNTDOWN_START = 3
QR_DISPLAY_MS = 30_000

APP_STYLE = """
QMainWindow { background-color: #181818; }
QWidget {
    background-color: #181818;
    color: white;
    font-family: Arial;
}
QLabel {
    color: white;
    background-color: transparent;
}
QPushButton {
    background-color: #e8a0bf;
    color: #181818;
    border: none;
    border-radius: 15px;
    padding: 20px;
    font-size: 20px;
    font-weight: bold;
}
QPushButton:hover { background-color: #f2bad1; }
QPushButton:pressed { background-color: #d47fa3; }
QPushButton:disabled { background-color: #777777; color: #cccccc; }
QComboBox {
    background-color: #292929;
    color: white;
    border: 2px solid #e8a0bf;
    border-radius: 12px;
    padding: 12px;
    font-size: 20px;
    font-weight: bold;
}
QComboBox::drop-down { border: none; width: 45px; }
QComboBox QAbstractItemView {
    background-color: #292929;
    color: white;
    selection-background-color: #e8a0bf;
    selection-color: #181818;
    font-size: 18px;
}
"""


def image_to_pixmap(image):
    """Convert a PIL image to a Qt pixmap without dangling buffer pointers."""
    image = image.convert("RGB")
    width, height = image.size
    raw = image.tobytes()
    qimage = QImage(raw, width, height, width * 3, QImage.Format.Format_RGB888)
    return QPixmap.fromImage(qimage.copy())


class UploadSignals(QObject):
    """Emitted from the upload thread; Qt dispatches UI slots on the GUI thread."""

    finished = pyqtSignal(bool, str)


class WallpaperScreen(QWidget):

    def __init__(self, wallpaper_path, overlay_opacity=0.35):
        super().__init__()

        self.wallpaper = QPixmap(wallpaper_path)
        self.overlay_opacity = overlay_opacity

    def paintEvent(self, event):
        painter = QPainter(self)

        if self.wallpaper.isNull():
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
            return

        scaled = self.wallpaper.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )

        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2

        painter.drawPixmap(x, y, scaled)

        painter.setOpacity(self.overlay_opacity)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)


class WelcomeScreen(WallpaperScreen):

    def __init__(self, start_callback):
        super().__init__(WALLPAPER_PATH, overlay_opacity=0.25)

        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(25)

        title = QLabel("BIG DAVE'S HOMEMADE PHOTOBOOTH")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Arial", 38, QFont.Weight.Bold))
        title.setStyleSheet("""
            background-color: transparent;
            color: white;
        """)

        subtitle = QLabel("Post this on Linkedin - no balls")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setFont(QFont("Arial", 20))
        subtitle.setStyleSheet("""
            background-color: transparent;
            color: white;
        """)

        start_button = QPushButton("TAP TO START")
        start_button.setMinimumSize(300, 90)
        start_button.clicked.connect(start_callback)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(30)
        layout.addWidget(start_button)

        self.setLayout(layout)

    def paintEvent(self, event):
        painter = QPainter(self)

        if self.wallpaper.isNull():
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
            return

        scaled = self.wallpaper.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )

        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2

        painter.drawPixmap(x, y, scaled)

        # Dark overlay for text readability
        painter.setOpacity(0.25)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)


class FilterScreen(WallpaperScreen):
    """The only live-preview screen; countdown is shown over this same view."""

    def __init__(self, camera, back_callback, capture_callback):
        super().__init__(SECONDARY_WALLPAPER_PATH, overlay_opacity=0.35)
        self.camera = camera
        self.capture_callback = capture_callback
        self.selected_filter = "original"
        self.countdown_remaining = 0
        self.is_counting_down = False
        self.is_capturing = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 25, 40, 25)
        layout.setSpacing(15)

        self.title = QLabel("Choose Your Filter")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setFont(QFont("Arial", 32, QFont.Weight.Bold))

        self.instructions = QLabel("Pick a look for your photo!")
        self.instructions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.instructions.setFont(QFont("Arial", 16))

        self.filter_dropdown = QComboBox()
        self.filter_dropdown.setMinimumHeight(65)
        self.filter_dropdown.addItem("Original", "original")
        self.filter_dropdown.addItem("Rio", "rio")
        self.filter_dropdown.addItem("Y2K Dream", "y2k")
        self.filter_dropdown.addItem("Disposable Camera", "disposable")
        self.filter_dropdown.addItem("VHS", "vhs")
        self.filter_dropdown.addItem("Cyberpop", "cyberpop")
        self.filter_dropdown.addItem("Black & White", "bw")
        self.filter_dropdown.currentIndexChanged.connect(self.on_filter_changed)

        # Layout overlay via transparent child label; stays centered on preview.
        preview_container = QWidget()
        preview_container.setStyleSheet(
            "background-color: #333333; border-radius: 15px;"
        )
        preview_layout = QVBoxLayout(preview_container)
        preview_layout.setContentsMargins(0, 0, 0, 0)
        self.preview = QLabel("Camera preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(400, 300)
        self.preview.setStyleSheet(
            "background-color: #333333; border: 2px solid #666666;"
        )
        preview_layout.addWidget(self.preview)
        self.countdown_overlay = QLabel(self.preview)
        self.preview.installEventFilter(self)
        self.countdown_overlay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdown_overlay.setFont(QFont("Arial", 120, QFont.Weight.Bold))
        self.countdown_overlay.setStyleSheet(
            "background-color: rgba(0, 0, 0, 95); color: white; border: none;"
        )
        self.countdown_overlay.hide()

        self.selection_label = QLabel("Selected: Original")
        self.selection_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.selection_label.setFont(QFont("Arial", 18, QFont.Weight.Bold))

        nav = QHBoxLayout()
        nav.setSpacing(20)
        self.back_button = QPushButton("BACK")
        self.back_button.setMinimumSize(180, 75)
        self.back_button.clicked.connect(back_callback)
        self.capture_button = QPushButton("TAKE PHOTO")
        self.capture_button.setMinimumSize(250, 75)
        self.capture_button.clicked.connect(self.start_countdown)
        nav.addWidget(self.back_button)
        nav.addWidget(self.capture_button)

        layout.addWidget(self.title)
        layout.addWidget(self.instructions)
        layout.addWidget(self.filter_dropdown)
        layout.addWidget(preview_container, stretch=1)
        layout.addWidget(self.selection_label)
        layout.addLayout(nav)

        self.preview_timer = QTimer(self)
        self.preview_timer.timeout.connect(self.update_preview)
        self.countdown_timer = QTimer(self)
        self.countdown_timer.timeout.connect(self.countdown_tick)

    def eventFilter(self, watched, event):
        if watched is self.preview:
            self.countdown_overlay.setGeometry(self.preview.rect())
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.is_capturing:
            self.preview_timer.start(PREVIEW_INTERVAL_MS)

    def hideEvent(self, event):
        self.preview_timer.stop()
        self.countdown_timer.stop()
        super().hideEvent(event)

    def on_filter_changed(self, index):
        if index < 0:
            return
        self.selected_filter = self.filter_dropdown.itemData(index)
        self.selection_label.setText(
            f"Selected: {self.filter_dropdown.itemText(index)}"
        )

    def update_preview(self):
        if self.camera is None or self.is_capturing:
            return
        try:
            frame = self.camera.capture_array("main")
            image = apply_filter(Image.fromarray(frame), self.selected_filter)
            pixmap = image_to_pixmap(image)
            self.preview.setPixmap(
                pixmap.scaled(
                    self.preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            self.countdown_overlay.setGeometry(self.preview.rect())
            self.countdown_overlay.raise_()
        except Exception as error:
            print("Filter preview error:", error)

    def start_countdown(self):
        if self.is_counting_down or self.is_capturing:
            return
        if self.camera is None:
            self.instructions.setText("Camera unavailable. Please ask for assistance.")
            return

        self.is_counting_down = True
        self.countdown_remaining = COUNTDOWN_START
        self.capture_button.setEnabled(False)
        self.back_button.setEnabled(False)
        self.filter_dropdown.setEnabled(False)
        self.title.setText("Get Ready!")
        self.instructions.setText("Look at the camera and smile!")
        self.countdown_overlay.setText(str(self.countdown_remaining))
        self.countdown_overlay.setGeometry(self.preview.rect())
        self.countdown_overlay.show()
        self.countdown_overlay.raise_()
        self.countdown_timer.start(1000)

    def countdown_tick(self):
        self.countdown_remaining -= 1
        if self.countdown_remaining > 0:
            self.countdown_overlay.setText(str(self.countdown_remaining))
            return

        self.countdown_timer.stop()
        self.is_counting_down = False
        self.is_capturing = True
        self.preview_timer.stop()
        self.countdown_overlay.setText("SMILE!")
        self.instructions.setText("Capturing photo...")
        # Release the GUI to draw the final overlay before taking the picture.
        QTimer.singleShot(150, self.capture_callback)

    def reset(self):
        self.countdown_timer.stop()
        self.is_counting_down = False
        self.is_capturing = False
        self.countdown_overlay.hide()
        self.title.setText("Choose Your Filter")
        self.instructions.setText("Pick a look for your photo!")
        self.capture_button.setEnabled(True)
        self.back_button.setEnabled(True)
        self.filter_dropdown.setEnabled(True)
        self.filter_dropdown.setCurrentIndex(0)
        self.on_filter_changed(0)


class QRScreen(WallpaperScreen):
    """Displays upload state and, after success, a QR for the public gallery."""

    def __init__(self, home_callback, retry_callback):
        super().__init__(SECONDARY_WALLPAPER_PATH, overlay_opacity=0.35)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(45, 30, 45, 30)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(18)

        self.title = QLabel("Saving Your Photo...")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setFont(QFont("Arial", 32, QFont.Weight.Bold))

        self.message = QLabel(
            "Uploading to Google Drive. Please keep this screen open."
        )
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.message.setFont(QFont("Arial", 18))

        self.qr_image = QLabel()
        self.qr_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_image.setFixedSize(290, 290)
        self.qr_image.hide()

        self.gallery_label = QLabel("Scan to open the party photo gallery")
        self.gallery_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.gallery_label.setWordWrap(True)
        self.gallery_label.hide()

        self.retry_button = QPushButton("RETRY UPLOAD")
        self.retry_button.clicked.connect(retry_callback)
        self.retry_button.hide()

        self.home_button = QPushButton("BACK TO START")
        self.home_button.clicked.connect(home_callback)
        self.home_button.setMinimumHeight(75)
        self.home_button.hide()

        layout.addWidget(self.title)
        layout.addWidget(self.message)
        layout.addWidget(self.qr_image, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.gallery_label)
        layout.addWidget(self.retry_button)
        layout.addWidget(self.home_button)

        qr = qrcode.QRCode(box_size=8, border=3)
        qr.add_data(GALLERY_URL)
        qr.make(fit=True)
        pil_image = qr.make_image(fill_color="black", back_color="white").convert("RGB")
        self.qr_pixmap = image_to_pixmap(pil_image)

    def show_uploading(self):
        self.title.setText("Saving Your Photo...")
        self.message.setText("Uploading to Google Drive. Please keep this screen open.")
        self.qr_image.hide()
        self.gallery_label.hide()
        self.retry_button.hide()
        self.home_button.hide()

    def show_success(self):
        self.title.setText("Your Photo Is Ready!")
        self.message.setText("Scan this QR code to see photos on the party website!")
        self.qr_image.setPixmap(
            self.qr_pixmap.scaled(
                self.qr_image.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        self.qr_image.show()
        self.gallery_label.show()
        self.retry_button.hide()
        self.home_button.show()

    def show_failure(self, message):
        self.title.setText("Upload Failed")
        self.message.setText(
            "Your photo is saved on this Raspberry Pi, but it did not upload. "
            "Please retry or ask the host for help.\n" + message
        )
        self.qr_image.hide()
        self.gallery_label.hide()
        self.retry_button.show()
        self.home_button.show()


class Photobooth(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Raspberry Pi Photobooth")
        PHOTO_DIRECTORY.mkdir(parents=True, exist_ok=True)

        self.camera = None
        try:
            self.camera = Picamera2()
            config = self.camera.create_preview_configuration(
                main={"size": (PREVIEW_WIDTH, PREVIEW_HEIGHT), "format": "RGB888"}
            )
            self.camera.configure(config)
            self.camera.start()
            self.camera.set_controls(
                {
                    "AfMode": controls.AfModeEnum.Continuous,
                    "AfRange": controls.AfRangeEnum.Normal,
                    "AeEnable": True,
                    "AwbEnable": True,
                    "AwbMode": controls.AwbModeEnum.Auto,
                    "Brightness": 0.0,
                    "Contrast": 1.0,
                    "Saturation": 1.0,
                    "Sharpness": 1.2,
                }
            )
            print(self.camera.camera_configuration())
            print("Camera initialized successfully!")
        except Exception as error:
            print("Camera initialization failed:", error)
            if self.camera is not None:
                try:
                    self.camera.close()
                except Exception:
                    pass
            self.camera = None

        self.screens = QStackedWidget()
        self.welcome_screen = WelcomeScreen(self.start_photobooth)
        self.filter_screen = FilterScreen(
            self.camera, self.return_home, self.capture_photo
        )
        self.qr_screen = QRScreen(self.return_home, self.retry_upload)
        self.screens.addWidget(self.welcome_screen)
        self.screens.addWidget(self.filter_screen)
        self.screens.addWidget(self.qr_screen)
        self.setCentralWidget(self.screens)
        self.setStyleSheet(APP_STYLE)

        self.upload_signals = UploadSignals()
        self.upload_signals.finished.connect(self.on_upload_finished)
        self.upload_in_progress = False
        self.pending_photo = None
        self.reset_timer = QTimer(self)
        self.reset_timer.setSingleShot(True)
        self.reset_timer.timeout.connect(self.return_home)

        self.showFullScreen()

    def start_photobooth(self):
        if self.upload_in_progress:
            return
        self.reset_timer.stop()
        self.filter_screen.reset()
        self.screens.setCurrentWidget(self.filter_screen)

    def capture_photo(self):
        if self.camera is None:
            self.filter_screen.reset()
            self.filter_screen.instructions.setText("Camera unavailable. Ask for help.")
            return

        try:
            frame = self.camera.capture_array("main")
            image = apply_filter(
                Image.fromarray(frame), self.filter_screen.selected_filter
            ).convert("RGB")
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            photo_path = PHOTO_DIRECTORY / f"photo_{timestamp}.jpg"
            image.save(photo_path, format="JPEG", quality=95)
            print(f"Photo saved locally: {photo_path}")
            self.pending_photo = photo_path
        except Exception as error:
            print("Capture error:", error)
            self.filter_screen.reset()
            self.filter_screen.instructions.setText("Photo capture failed. Try again.")
            return

        self.qr_screen.show_uploading()
        self.screens.setCurrentWidget(self.qr_screen)
        self.start_upload()

    def start_upload(self):
        if self.pending_photo is None or self.upload_in_progress:
            return
        self.reset_timer.stop()
        self.upload_in_progress = True
        self.qr_screen.show_uploading()
        photo_path = self.pending_photo

        def worker():
            try:
                result = upload_photo(str(photo_path.resolve()))
                if not result or not result.get("id"):
                    raise RuntimeError("Google Drive did not confirm the upload.")
                self.upload_signals.finished.emit(True, "")
            except Exception as error:
                print("Upload error:", error)
                self.upload_signals.finished.emit(False, str(error))

        threading.Thread(target=worker, daemon=True).start()

    def retry_upload(self):
        if self.pending_photo is not None and not self.upload_in_progress:
            self.start_upload()

    def on_upload_finished(self, success, message):
        self.upload_in_progress = False
        if success:
            self.qr_screen.show_success()
            self.reset_timer.start(QR_DISPLAY_MS)
        else:
            self.qr_screen.show_failure(message)

    def return_home(self):
        # Don't let a guest start a new capture while an upload is still running.
        if self.upload_in_progress:
            return
        self.reset_timer.stop()
        self.screens.setCurrentWidget(self.welcome_screen)
        self.filter_screen.reset()
        self.pending_photo = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.reset_timer.stop()
        self.filter_screen.preview_timer.stop()
        self.filter_screen.countdown_timer.stop()
        if self.camera is not None:
            self.camera.stop()
            self.camera.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Photobooth()
    sys.exit(app.exec())
