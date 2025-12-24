import sys
import json
import os
import winreg
import ctypes
import subprocess
from pynput import keyboard
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QCheckBox, QLineEdit, QPushButton,
                             QFileDialog, QListWidget, QListWidgetItem, QListView,
                             QKeySequenceEdit, QFileIconProvider, QSystemTrayIcon,
                             QMenu, QStyle, QLabel, QFrame, QAbstractItemView,
                             QInputDialog, QTextBrowser, QMessageBox)
from PySide6.QtCore import Qt, Signal, QObject, QFileInfo, QSize, QTimer, QEvent, QThread, QSortFilterProxyModel, QStandardPaths, QPoint
from PySide6.QtGui import QGuiApplication, QKeySequence, QPixmap, QIcon, QStandardItemModel, QStandardItem, QCursor

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller bundle """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

class HotkeySignals(QObject):
    trigger = Signal()

class CustomFilterProxyModel(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.aliases = {}

    def set_aliases(self, aliases):
        self.aliases = aliases

    def filterAcceptsRow(self, source_row, source_parent):
        model = self.sourceModel()
        index = model.index(source_row, 0, source_parent)
        app_name = model.data(index).lower()
        search_text = self.filterRegularExpression().pattern().lower()

        if not search_text:
            return True

        if search_text in app_name:
            return True

        for alias, target_name in self.aliases.items():
            if search_text in alias.lower() and target_name.lower() == app_name:
                return True
        return False

class ScanWorker(QThread):
    finished = Signal(dict)
    def run(self):
        apps = {}
        s_paths = [os.path.join(os.environ.get("ProgramData", ""), r"Microsoft\Windows\Start Menu\Programs"),
                   os.path.join(os.environ.get("AppData", ""), r"Microsoft\Windows\Start Menu\Programs")]
        for b in s_paths:
            if os.path.exists(b):
                for r, _, fs in os.walk(b):
                    for f in fs:
                        if f.endswith(".lnk"):
                            apps[f[:-4]] = os.path.join(r, f)

        roots = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                 (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall")]
        for r, b in roots:
            try:
                with winreg.OpenKey(r, b) as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        try:
                            sn = winreg.EnumKey(k, i)
                            with winreg.OpenKey(k, sn) as sk:
                                n = winreg.QueryValueEx(sk, "DisplayName")[0]
                                try:
                                    ic = winreg.QueryValueEx(sk, "DisplayIcon")[0].split(',')[0].strip('"')
                                    if os.path.exists(ic): apps[n] = ic
                                except: pass
                        except: continue
            except: continue
        self.finished.emit(apps)

class HelpWindow(QWidget):
    def __init__(self, logo_path):
        super().__init__()
        self.setWindowTitle("LardBlood AppLuncher - User Manual")
        self.resize(750, 700)
        self.setWindowIcon(QIcon(logo_path))
        self.setStyleSheet("background-color: #1e1e1e; color: white; border: 1px solid #333;")
        layout = QVBoxLayout(self)

        help_text = QTextBrowser()
        help_text.setHtml("""
            <h1 style='color: #107c10; text-align: center;'>LardBlood AppLuncher Guide</h1>
            <hr style='border: 1px solid #333;'>
            <h3 style='color: #107c10;'>1. Searching & Launching</h3>
            <p>Press <b>Ctrl+Shift+A</b> to open the Search Bar. You can now <b>click and drag</b> the window to any position on your screen.</p>
            <ul>
                <li><b>Typing:</b> Results update instantly. Search by name or nickname.</li>
                <li><b>Arrows:</b> Move up/down in the list.</li>
                <li><b>Enter:</b> Launch the selected item.</li>
            </ul>
            <h3 style='color: #107c10;'>2. Nicknames & Aliases</h3>
            <p>Right-click an app in Settings and select <b>'Set Custom Run Name'</b> (e.g., 'c' for Chrome).</p>
            <h3 style='color: #107c10;'>3. Fast System Access</h3>
            <p>Built-in access to: <b>This PC, Downloads, Documents, Control Panel, Network, Temp, Regedit, and GPedit</b>.</p>
        """)
        help_text.setStyleSheet("border: none; background: transparent; font-size: 15px; line-height: 1.6; padding: 10px;")
        layout.addWidget(help_text)

class AppLauncher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LardBlood AppLuncher")
        self.resize(900, 750)

        app_data_path = os.path.join(os.getenv('LOCALAPPDATA'), "LardBloodAppLuncher")
        os.makedirs(app_data_path, exist_ok=True)
        self.settings_file = os.path.join(app_data_path, "launcher_settings.json")
        self.logo_path = resource_path("LardBloodAppLuncher.ico")
        self.setWindowIcon(QIcon(self.logo_path))

        self.apps_data = {}
        self.manual_folders = []
        self.aliases = {}
        self.icon_cache = {}
        self.last_pos = None
        self.current_hotkey = "ctrl+shift+a"
        self.start_minimized = False

        # Drag variables
        self.drag_pos = QPoint()

        self.load_settings()
        self.add_strict_system_shortcuts()

        self.app_model = QStandardItemModel()
        self.proxy_model = CustomFilterProxyModel()
        self.proxy_model.setSourceModel(self.app_model)
        self.proxy_model.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.proxy_model.set_aliases(self.aliases)

        self.search_timer = QTimer()
        self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.perform_filter)

        self.hotkey_signals = HotkeySignals()
        self.hotkey_signals.trigger.connect(self.show_launcher)
        self.help_win = None

        self.init_launcher_ui()
        self.init_tray_icon()
        self.init_settings_ui()

        self.setup_hotkey(self.current_hotkey)
        self.check_startup_status()
        self.refresh_with_scan()

        if self.start_minimized:
            QTimer.singleShot(0, self.hide)

    def add_strict_system_shortcuts(self):
        system_tools = {
            "This PC": "shell:MyComputerFolder",
            "Control Panel": "shell:ControlPanelFolder",
            "Network Connections": "shell:ConnectionsFolder",
            "Temp Folder": os.environ.get('TEMP', ''),
            "Registry Editor": "regedit.exe",
            "Group Policy Editor": "gpedit.msc",
            "Documents": QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation),
            "Downloads": QStandardPaths.writableLocation(QStandardPaths.DownloadLocation),
            "Music": QStandardPaths.writableLocation(QStandardPaths.MusicLocation)
        }
        self.apps_data.update(system_tools)

    def init_settings_ui(self):
        container = QWidget(); container.setFocusPolicy(Qt.ClickFocus); self.setCentralWidget(container); container.installEventFilter(self)
        layout = QVBoxLayout(container)
        top_bar = QHBoxLayout()
        self.btn_help = QPushButton(); self.btn_help.setIcon(self.style().standardIcon(QStyle.SP_MessageBoxInformation)); self.btn_help.setFixedSize(30, 30); self.btn_help.clicked.connect(self.open_help); top_bar.addWidget(self.btn_help)
        self.startup_cb = QCheckBox("Start with Windows"); self.startup_cb.toggled.connect(self.toggle_startup); top_bar.addWidget(self.startup_cb)
        self.minimized_cb = QCheckBox("Start Minimized to System Tray"); self.minimized_cb.setChecked(self.start_minimized); self.minimized_cb.toggled.connect(self.toggle_minimized); top_bar.addWidget(self.minimized_cb); top_bar.addStretch(); layout.addLayout(top_bar)

        shortcut_bar = QHBoxLayout(); shortcut_bar.addWidget(QLabel("Global Launcher Shortcut :"))
        self.shortcut_rec = QKeySequenceEdit(QKeySequence(self.current_hotkey)); self.shortcut_rec.editingFinished.connect(self.update_recorded_shortcut); shortcut_bar.addWidget(self.shortcut_rec); layout.addLayout(shortcut_bar)

        btn_layout = QHBoxLayout()
        self.btn_scan = QPushButton(" Deep Scan All Apps (also resets apps)")
        self.btn_scan.clicked.connect(self.refresh_with_scan)
        self.btn_manual_add = QPushButton(" Add File or Folder")
        self.btn_manual_add.clicked.connect(self.manual_add_dialog)
        btn_layout.addWidget(self.btn_scan); btn_layout.addWidget(self.btn_manual_add); layout.addLayout(btn_layout)

        lists_layout = QHBoxLayout()
        app_vbox = QVBoxLayout(); app_vbox.addWidget(QLabel("INSTALLED APPLICATIONS"))
        self.app_list_settings = QListWidget(); self.app_list_settings.setIconSize(QSize(24, 24)); self.app_list_settings.setStyleSheet("background-color: #1e1e1e; color: white;")
        self.app_list_settings.setContextMenuPolicy(Qt.CustomContextMenu); self.app_list_settings.customContextMenuRequested.connect(self.open_context_menu)

        folder_vbox = QVBoxLayout(); folder_vbox.addWidget(QLabel("FOLDERS & SYSTEM"))
        self.folder_list_settings = QListWidget(); self.folder_list_settings.setIconSize(QSize(24, 24)); self.folder_list_settings.setStyleSheet("background-color: #1e1e1e; color: white;")
        self.folder_list_settings.setContextMenuPolicy(Qt.CustomContextMenu); self.folder_list_settings.customContextMenuRequested.connect(self.open_context_menu)

        self.btn_reset_folders = QPushButton("Reset Folders to Default")
        self.btn_reset_folders.clicked.connect(self.reset_folders_to_default)

        app_vbox.addWidget(self.app_list_settings); folder_vbox.addWidget(self.folder_list_settings); folder_vbox.addWidget(self.btn_reset_folders)
        lists_layout.addLayout(app_vbox); lists_layout.addLayout(folder_vbox); layout.addLayout(lists_layout)

    def init_launcher_ui(self):
        self.launcher_window = QWidget(); self.launcher_window.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.launcher_window.setFixedSize(500, 450); self.launcher_window.setWindowIcon(QIcon(self.logo_path)); self.launcher_window.installEventFilter(self)

        # ADDED: Mouse dragging support for the launcher window
        self.launcher_window.mousePressEvent = self.launcher_mousePressEvent
        self.launcher_window.mouseMoveEvent = self.launcher_mouseMoveEvent

        self.launcher_window.setStyleSheet("""
            QWidget { background-color: #2D2D2D; border: 2px solid #3E3E3E; border-radius: 15px; }
            QLineEdit { background-color: #1E1E1E; color: white; border: 1px solid #444; border-radius: 8px; padding: 10px; font-size: 16px; }
            QListView { background-color: #1E1E1E; color: white; border: none; outline: none; }
            QListView::item:selected { background-color: #107c10; border-radius: 5px; }
            QLabel#BrandLabel { color: #107c10; font-weight: bold; font-size: 14px; border: none; }
        """)
        l_layout = QVBoxLayout(self.launcher_window)
        brand_bar = QHBoxLayout(); logo_label = QLabel()
        if os.path.exists(self.logo_path): logo_label.setPixmap(QPixmap(self.logo_path).scaled(24, 24, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        logo_label.setStyleSheet("border: none;"); brand_bar.addWidget(logo_label)
        brand_text = QLabel("LardBlood AppLuncher"); brand_text.setObjectName("BrandLabel"); brand_bar.addWidget(brand_text); brand_bar.addStretch(); l_layout.addLayout(brand_bar)

        self.search_box = QLineEdit(); self.search_box.setPlaceholderText("Search..."); self.search_box.textChanged.connect(lambda: self.search_timer.start(150))
        l_layout.addWidget(self.search_box)
        self.launcher_view = QListView(); self.launcher_view.setModel(self.proxy_model); self.launcher_view.setIconSize(QSize(32, 32)); self.launcher_view.doubleClicked.connect(self.execute_selected_app); l_layout.addWidget(self.launcher_view)
        self.search_box.returnPressed.connect(self.execute_selected_app)

    # DRAG LOGIC
    def launcher_mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.launcher_window.frameGeometry().topLeft()
            event.accept()

    def launcher_mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton:
            self.launcher_window.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def reset_folders_to_default(self):
        self.manual_folders = []
        self.add_strict_system_shortcuts()
        self.update_launcher_model()
        self.refresh_settings_lists()
        self.save_settings()

    def toggle_minimized(self, checked):
        self.start_minimized = checked; self.save_settings()

    def perform_filter(self):
        self.proxy_model.setFilterFixedString(self.search_box.text())
        if self.proxy_model.rowCount() > 0: self.launcher_view.setCurrentIndex(self.proxy_model.index(0, 0))

    def refresh_with_scan(self):
        self.worker = ScanWorker(); self.worker.finished.connect(self.on_scan_finished); self.worker.start()

    def on_scan_finished(self, new_apps):
        self.apps_data.update(new_apps); self.update_launcher_model(); self.refresh_settings_lists(); self.save_settings()

    def update_launcher_model(self):
        self.app_model.clear(); icon_provider = QFileIconProvider()
        clean_folders = ["This PC", "Control Panel", "Network Connections", "Temp Folder", "Registry Editor", "Group Policy Editor", "Documents", "Downloads", "Music"]
        for name, path in sorted(self.apps_data.items()):
            if "shell:" in str(path) and name not in clean_folders: continue
            item = QStandardItem(name)
            if name not in self.icon_cache: self.icon_cache[name] = self.get_safe_icon(path, name, icon_provider)
            item.setIcon(self.icon_cache[name]); self.app_model.appendRow(item)
        self.proxy_model.set_aliases(self.aliases)

    def get_safe_icon(self, path, name, provider):
        if "shell:" in str(path) or (os.path.exists(str(path)) and os.path.isdir(str(path))):
            return self.style().standardIcon(QStyle.SP_DirIcon)
        icon = provider.icon(QFileInfo(str(path)))
        return icon if not icon.isNull() else self.style().standardIcon(QStyle.SP_FileIcon)

    def refresh_settings_lists(self):
        if hasattr(self, 'app_list_settings'):
            self.app_list_settings.clear(); self.folder_list_settings.clear()
            clean_folders = ["This PC", "Control Panel", "Network Connections", "Temp Folder", "Registry Editor", "Group Policy Editor", "Documents", "Downloads", "Music"]
            icon_provider = QFileIconProvider()
            for name, path in sorted(self.apps_data.items()):
                item = QListWidgetItem(name)
                if name not in self.icon_cache: self.icon_cache[name] = self.get_safe_icon(path, name, icon_provider)
                item.setIcon(self.icon_cache[name])
                if name in clean_folders or name in self.manual_folders: self.folder_list_settings.addItem(item)
                elif "shell:" not in str(path): self.app_list_settings.addItem(item)

    def manual_add_dialog(self):
        choice = QMenu(self); choice.addAction("Add App (.exe)", self.browse_app); choice.addAction("Add Folder", self.browse_folder); choice.exec(QCursor.pos())

    def browse_app(self):
        fp, _ = QFileDialog.getOpenFileName(self, "Select App", "", "Executables (*.exe *.lnk)")
        if fp: self.apps_data[QFileInfo(fp).baseName()] = fp; self.update_launcher_model(); self.refresh_settings_lists(); self.save_settings()

    def browse_folder(self):
        f = QFileDialog.getExistingDirectory(self, "Select Folder", "", QFileDialog.ShowDirsOnly)
        if f:
            n = os.path.basename(f) or f; self.apps_data[n] = f
            if n not in self.manual_folders: self.manual_folders.append(n)
            self.update_launcher_model(); self.refresh_settings_lists(); self.save_settings()

    def open_context_menu(self, pos):
        list_widget = self.sender()
        item = list_widget.itemAt(pos)
        if item:
            m = QMenu(); m.addAction("Set Custom Run Name", lambda: self.set_custom_alias(item.text())); m.addAction("Remove Item", lambda: self.remove_app(item.text())); m.exec(list_widget.mapToGlobal(pos))

    def set_custom_alias(self, name):
        current_alias = next((k for k, v in self.aliases.items() if v == name), "")
        alias, ok = QInputDialog.getText(self, "Custom Run Name", f"Alias for '{name}':", QLineEdit.Normal, current_alias)
        if ok:
            to_del = [k for k, v in self.aliases.items() if v == name]
            for k in to_del: del self.aliases[k]
            if alias.strip(): self.aliases[alias.strip()] = name
            self.save_settings(); self.update_launcher_model()

    def remove_app(self, name):
        if name in self.apps_data: del self.apps_data[name]
        if name in self.manual_folders: self.manual_folders.remove(name)
        self.update_launcher_model(); self.refresh_settings_lists(); self.save_settings()

    def execute_selected_app(self):
        idx = self.launcher_view.currentIndex()
        if idx.isValid():
            name = self.proxy_model.data(idx); path = self.apps_data.get(name)
            if path:
                try: os.startfile(path); self.close_launcher()
                except: subprocess.Popen(['explorer', path], shell=False, creationflags=0x08000000); self.close_launcher()

    def force_focus(self):
        hwnd = self.launcher_window.winId()
        ctypes.windll.user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)
        ctypes.windll.user32.ShowWindow(hwnd, 5); ctypes.windll.user32.SetForegroundWindow(hwnd)
        self.launcher_window.activateWindow(); self.search_box.setFocus()

    def show_launcher(self):
        self.search_box.clear(); self.perform_filter()
        if self.last_pos: self.launcher_window.move(self.last_pos[0], self.last_pos[1])
        self.launcher_window.show(); QTimer.singleShot(50, self.force_focus)

    def eventFilter(self, obj, event):
        if hasattr(self, 'app_list_settings') and obj == self.centralWidget() and event.type() == QEvent.MouseButtonPress:
            self.app_list_settings.clearSelection(); self.folder_list_settings.clearSelection()
        if hasattr(self, 'launcher_window') and obj == self.launcher_window:
            if event.type() == QEvent.WindowDeactivate: self.close_launcher(); return True
            if event.type() == QEvent.KeyPress:
                key = event.key()
                if key == Qt.Key_Escape: self.close_launcher(); return True
                elif key in [Qt.Key_Up, Qt.Key_Down]:
                    row_count = self.proxy_model.rowCount()
                    if row_count > 0:
                        current_row = self.launcher_view.currentIndex().row()
                        new_row = current_row - 1 if key == Qt.Key_Up else current_row + 1
                        new_row = max(0, min(new_row, row_count - 1))
                        self.launcher_view.setCurrentIndex(self.proxy_model.index(new_row, 0))
                    return True
        return super().eventFilter(obj, event)

    def init_tray_icon(self):
        self.tray = QSystemTrayIcon(QIcon(self.logo_path), self)
        m = QMenu(); m.addAction("Settings", self.showNormal); m.addAction("Exit", QApplication.instance().quit); self.tray.setContextMenu(m); self.tray.show()

    def save_settings(self):
        with open(self.settings_file, 'w') as f:
            json.dump({"apps": self.apps_data, "manual": self.manual_folders, "aliases": self.aliases,
                       "pos": self.last_pos, "key": self.current_hotkey, "minimized": self.start_minimized}, f)

    def load_settings(self):
        if os.path.exists(self.settings_file):
            try:
                with open(self.settings_file, 'r') as f:
                    d = json.load(f); self.apps_data = d.get("apps",{}); self.manual_folders = d.get("manual", []); self.aliases = d.get("aliases", {}); self.last_pos = d.get("pos"); self.current_hotkey = d.get("key","ctrl+shift+a"); self.start_minimized = d.get("minimized", False)
            except: pass

    def setup_hotkey(self, hs):
        if hasattr(self, 'listener') and self.listener: self.listener.stop()
        m = {'ctrl': '<ctrl>', 'shift': '<shift>', 'alt': '<alt>', 'cmd': '<cmd>'}
        p = [m.get(x, x) for x in hs.split('+')]
        try: self.listener = keyboard.GlobalHotKeys({'+'.join(p): lambda: self.hotkey_signals.trigger.emit()}); self.listener.start()
        except: pass

    def toggle_startup(self, checked):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
                if checked: winreg.SetValueEx(k, "AppLauncher", 0, winreg.REG_SZ, f'"{os.path.realpath(sys.executable)}"')
                else: winreg.DeleteValue(k, "AppLauncher")
        except: pass

    def check_startup_status(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as k:
                winreg.QueryValueEx(k, "AppLauncher"); self.startup_cb.setChecked(True)
        except: self.startup_cb.setChecked(False)

    def update_recorded_shortcut(self):
        seq = self.shortcut_rec.keySequence()
        if not seq.isEmpty():
            combo = seq.toString(QKeySequence.NativeText).lower().replace(" ", "")
            self.setup_hotkey(combo); self.current_hotkey = combo; self.save_settings()

    def close_launcher(self):
        pos = self.launcher_window.pos(); self.last_pos = [pos.x(), pos.y()]; self.save_settings(); self.launcher_window.hide()

    def open_help(self):
        if not self.help_win: self.help_win = HelpWindow(self.logo_path)
        self.help_win.show(); self.help_win.raise_()

if __name__ == "__main__":
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "LardBloodAppLuncherMutex")
    if ctypes.windll.kernel32.GetLastError() == 183:
        error_app = QApplication(sys.argv); QMessageBox.critical(None, "Error", "LardBlood AppLuncher is already running!"); sys.exit(0)
    try: ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LardBlood.AppLuncher.1.0')
    except: pass
    app = QApplication(sys.argv); app.setQuitOnLastWindowClosed(False); gui = AppLauncher(); gui.show(); sys.exit(app.exec())
