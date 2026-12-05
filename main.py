import sys
import os
from datetime import datetime

from picamera2 import Picamera2
from libcamera import controls
from PIL import Image
from filters import apply_filter

from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QComboBox,
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QImage, QPixmap

from google_drive import upload_photo
import threading

# ----------------------------------
# Configuration
# ----------------------------------

PHOTO_DIRECTORY = "photos"

PREVIEW_WIDTH = 1280
PREVIEW_HEIGHT = 720


# ----------------------------------
# Application Styling
# ----------------------------------

APP_STYLE = """
QMainWindow {
    background-color: #181818;
}

QWidget {
    background-color: #181818;
    color: white;
    font-family: Arial;
}

QLabel {
    color: white;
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

QPushButton:hover {
    background-color: #f2bad1;
}

QPushButton:pressed {
    background-color: #d47fa3;
}

QPushButton:disabled {
    background-color: #777777;
    color: #cccccc;
}

QComboBox {
    background-color: #292929;
    color: white;
    border: 2px solid #e8a0bf;
    border-radius: 12px;
    padding: 12px;
    font-size: 20px;
    font-weight: bold;
}

QComboBox::drop-down {
    border: none;
    width: 45px;
}

QComboBox QAbstractItemView {
    background-color: #292929;
    color: white;
    selection-background-color: #e8a0bf;
    selection-color: #181818;
    font-size: 18px;
}
"""


# ----------------------------------
# Welcome Screen
# ----------------------------------


class WelcomeScreen(QWidget):

    def __init__(self, start_callback):
        super().__init__()

        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(25)

        title = QLabel("PHOTOBOOTH")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Arial", 38, QFont.Weight.Bold))

        subtitle = QLabel("Capture a memory!")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setFont(QFont("Arial", 20))

        start_button = QPushButton("TAP TO START")
        start_button.setMinimumSize(300, 90)
        start_button.clicked.connect(start_callback)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(30)
        layout.addWidget(start_button)

        self.setLayout(layout)


# ----------------------------------
# Filter Selection Screen
# ----------------------------------


class FilterScreen(QWidget):

    def __init__(self, camera, continue_callback, back_callback):
        super().__init__()

        self.camera = camera
        self.continue_callback = continue_callback
        self.back_callback = back_callback
        self.selected_filter = "original"

        layout = QVBoxLayout()
        layout.setContentsMargins(40, 25, 40, 25)
        layout.setSpacing(15)

        title = QLabel("Choose Your Filter")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Arial", 32, QFont.Weight.Bold))

        instructions = QLabel("Pick a look for your photo!")
        instructions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        instructions.setFont(QFont("Arial", 16))

        self.preview = QLabel("Camera preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(400, 300)
        self.preview.setStyleSheet("""
            background-color: #333333;
            border: 2px solid #666666;
            border-radius: 15px;
        """)

        self.selection_label = QLabel("Selected: Original")
        self.selection_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.selection_label.setFont(QFont("Arial", 18, QFont.Weight.Bold))

        # Filter dropdown
        self.filter_dropdown = QComboBox()
        self.filter_dropdown.setMinimumHeight(65)
        self.filter_dropdown.setFont(QFont("Arial", 18))

        self.filter_dropdown.addItem("Original", "original")
        self.filter_dropdown.addItem("Rio", "rio")
        self.filter_dropdown.addItem("Y2K Dream", "y2k")
        self.filter_dropdown.addItem("Disposable Camera", "disposable")
        self.filter_dropdown.addItem("VHS", "vhs")
        self.filter_dropdown.addItem("Cyberpop", "cyberpop")
        self.filter_dropdown.addItem("Black & White", "bw")

        self.filter_dropdown.currentIndexChanged.connect(self.on_filter_changed)

        # Navigation buttons
        navigation_layout = QHBoxLayout()
        navigation_layout.setSpacing(20)

        back_button = QPushButton("BACK")
        back_button.setMinimumSize(180, 75)
        back_button.clicked.connect(back_callback)

        continue_button = QPushButton("CONTINUE")
        continue_button.setMinimumSize(250, 75)
        continue_button.clicked.connect(self.continue_callback)

        navigation_layout.addWidget(back_button)
        navigation_layout.addWidget(continue_button)

        layout.addWidget(title)
        layout.addWidget(instructions)
        layout.addWidget(self.filter_dropdown)
        layout.addWidget(self.preview, stretch=1)
        layout.addWidget(self.selection_label)
        layout.addLayout(navigation_layout)

        self.setLayout(layout)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_preview)

    def set_filter(self, filter_name):
        self.selected_filter = filter_name

        display_name = filter_name.capitalize()
        self.selection_label.setText(f"Selected: {display_name}")

    def on_filter_changed(self, index):
        filter_name = self.filter_dropdown.itemData(index)

        self.set_filter(filter_name)

    def update_preview(self):
        if self.camera is None:
            return

        try:
            frame = self.camera.capture_array("main")

            image = Image.fromarray(frame)
            image = apply_filter(image, self.selected_filter)
            image = image.convert("RGB")

            width, height = image.size
            image_data = image.tobytes()

            qimage = QImage(
                image_data, width, height, width * 3, QImage.Format.Format_RGB888
            ).copy()

            pixmap = QPixmap.fromImage(qimage)

            scaled_pixmap = pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

            self.preview.setPixmap(scaled_pixmap)

        except Exception as error:
            print("Filter preview error:", error)

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start(100)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)


# ----------------------------------
# Camera Screen
# ----------------------------------


class CameraScreen(QWidget):

    def __init__(self, back_callback, camera):

        super().__init__()

        self.camera = camera

        self.selected_filter = "original"

        layout = QVBoxLayout()
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(15)

        # Title
        title = QLabel("Get Ready!")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setFont(QFont("Arial", 32, QFont.Weight.Bold))

        instructions = QLabel("Position yourself in front of the camera")
        instructions.setAlignment(Qt.AlignmentFlag.AlignCenter)
        instructions.setFont(QFont("Arial", 16))

        # Live camera preview
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(400, 300)
        self.preview.setStyleSheet("""
            background-color: #333333;
            border: 2px solid #666666;
            border-radius: 15px;
        """)

        # Status message
        self.status = QLabel("Camera ready")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(20)

        back_button = QPushButton("BACK")
        back_button.setMinimumSize(180, 75)
        back_button.clicked.connect(back_callback)

        self.capture_button = QPushButton("TAKE PHOTO")
        self.capture_button.setMinimumSize(250, 75)
        self.capture_button.clicked.connect(self.capture_photo)

        button_layout.addWidget(back_button)
        button_layout.addWidget(self.capture_button)

        layout.addWidget(title)
        layout.addWidget(instructions)
        layout.addWidget(self.preview, stretch=1)
        layout.addWidget(self.status)
        layout.addLayout(button_layout)

        self.setLayout(layout)
        # test

        # Update camera preview approximately 30 times/sec
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_preview)

    # ----------------------------------
    # Show / Hide Camera Preview
    # ----------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start(33)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    # ----------------------------------
    # Update Live Preview
    # ----------------------------------

    def update_preview(self):

        if self.camera is None:
            return

        try:
            frame = self.camera.capture_array("main")

            image = Image.fromarray(frame)
            image = apply_filter(image, self.selected_filter)
            image = image.convert("RGB")

            width, height = image.size
            image_data = image.tobytes()

            qimage = QImage(
                image_data, width, height, width * 3, QImage.Format.Format_RGB888
            ).copy()

            pixmap = QPixmap.fromImage(qimage)

            scaled_pixmap = pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

            self.preview.setPixmap(scaled_pixmap)

        except Exception as error:
            print("Camera preview error:", error)

    # ----------------------------------
    # Capture Photo
    # ----------------------------------

    def capture_photo(self):

        if self.camera is None:
            self.status.setText("Camera unavailable")
            return

        self.capture_button.setEnabled(False)
        self.status.setText("Capturing photo...")

        try:
            # Capture image from camera
            frame = self.camera.capture_array("main")

            # Generate unique filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

            filename = f"photo_{timestamp}.jpg"

            filepath = os.path.join(PHOTO_DIRECTORY, filename)

            # Save image
            image = Image.fromarray(frame)

            # Apply selected filter
            image = apply_filter(image, self.selected_filter)

            image.save(filepath, quality=95)

            # Upload photo to Google Drive in the background
            threading.Thread(
                target=upload_photo, args=(os.path.abspath(filepath),), daemon=True
            ).start()

            self.status.setText(f"Photo saved: {filename}")

            print(f"Photo saved successfully: {filepath}")

        except Exception as error:

            self.status.setText("Photo capture failed")
            print("Capture error:", error)

        finally:
            self.capture_button.setEnabled(True)


# ----------------------------------
# Main Photobooth Application
# ----------------------------------


class Photobooth(QMainWindow):

    def __init__(self):

        super().__init__()

        self.setWindowTitle("Raspberry Pi Photobooth")

        # Create photo directory
        os.makedirs(PHOTO_DIRECTORY, exist_ok=True)

        # ----------------------------------
        # Initialize Camera
        # ----------------------------------

        self.camera = None

        try:

            self.camera = Picamera2()

            camera_config = self.camera.create_preview_configuration(
                main={"size": (PREVIEW_WIDTH, PREVIEW_HEIGHT), "format": "RGB888"}
            )

            self.camera.configure(camera_config)
            self.camera.start()

            # Camera Settings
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

        # ----------------------------------
        # Screen Manager
        # ----------------------------------

        self.screens = QStackedWidget()

        self.welcome_screen = WelcomeScreen(self.start_photobooth)

        self.filter_screen = FilterScreen(
            self.camera, self.continue_to_camera, self.return_home
        )

        self.camera_screen = CameraScreen(self.return_to_filters, self.camera)

        self.screens.addWidget(self.welcome_screen)
        self.screens.addWidget(self.filter_screen)
        self.screens.addWidget(self.camera_screen)

        self.setCentralWidget(self.screens)

        self.setStyleSheet(APP_STYLE)

        # Fullscreen
        self.showFullScreen()

    # ----------------------------------
    # Navigation
    # ----------------------------------

    def start_photobooth(self):
        self.screens.setCurrentWidget(self.filter_screen)

    def continue_to_camera(self):
        # Pass the selected filter to the camera screen
        self.camera_screen.selected_filter = self.filter_screen.selected_filter

        self.screens.setCurrentWidget(self.camera_screen)

    def return_to_filters(self):
        self.screens.setCurrentWidget(self.filter_screen)

    def return_home(self):
        self.screens.setCurrentWidget(self.welcome_screen)

    # ----------------------------------
    # Keyboard Controls
    # ----------------------------------

    def keyPressEvent(self, event):

        if event.key() == Qt.Key.Key_Escape:
            self.close()

        else:
            super().keyPressEvent(event)

    # ----------------------------------
    # Clean Up Camera
    # ----------------------------------

    def closeEvent(self, event):

        self.camera_screen.timer.stop()

        if self.camera is not None:
            self.camera.stop()
            self.camera.close()

        event.accept()


# ----------------------------------
# Run Application
# ----------------------------------

if __name__ == "__main__":

    app = QApplication(sys.argv)

    window = Photobooth()

    sys.exit(app.exec())
