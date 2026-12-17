import os
import re
import shutil
import subprocess
import shlex
from typing import List, Tuple, Optional
from PyQt6.QtCore import Qt, pyqtSignal, QSize, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QSpinBox, QComboBox,
    QPushButton, QLabel, QFileDialog, QMessageBox, QFrame, QScrollArea, QCheckBox,
    QGraphicsOpacityEffect
)
from PyQt6.QtGui import QIcon, QPixmap
from webapp_manager import floorp
from webapp_manager.i18n import tr
from webapp_manager.constants import ICONS_DIR, DEFAULT_USER_DATA_BASE, NO_ICON
from webapp_manager.utils import get_icon_pixmap, get_rounded_pixmap, migrate_profile_if_needed
from webapp_manager.desktop_manager import DesktopManager
from webapp_manager.kwin_manager import KWinRuleManager
from webapp_manager.browser_detector import BrowserDetector
from webapp_manager.models import Webapp
from webapp_manager.widgets.decorations import (
    DotMatrixCanvas, HankoBadge, TechnicalCrosshairs, VerticalKanjiRuler, StatusIndicatorPill
)

def create_bento_card(title: str, hanko_symbol: str = "設", use_dot_matrix: bool = True) -> Tuple[QFrame, QVBoxLayout]:
    """Helper to create a Bento Grid modular card container with oriental brutalist styling and dot matrix background."""
    if use_dot_matrix:
        card = DotMatrixCanvas(dot_spacing=18, dot_color="rgba(222, 223, 215, 0.04)")
    else:
        card = QFrame()
        card.setProperty("class", "bentoCard")
        
    card_layout = QVBoxLayout(card)
    card_layout.setContentsMargins(20, 18, 20, 18)
    card_layout.setSpacing(14)
    
    header_layout = QHBoxLayout()
    header_layout.setContentsMargins(0, 0, 0, 6)
    header_layout.setSpacing(8)
    
    if hanko_symbol:
        hanko = HankoBadge(hanko_symbol, style_variant="blue" if hanko_symbol != "規" else "vermilion")
        header_layout.addWidget(hanko)
    
    lbl_title = QLabel(title)
    lbl_title.setObjectName("sectionTitle")
    header_layout.addWidget(lbl_title)
    header_layout.addStretch()
    
    cross = TechnicalCrosshairs(3)
    header_layout.addWidget(cross)
    
    card_layout.addLayout(header_layout)
    return card, card_layout

def create_field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("fieldLabel")
    lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return lbl
    return lbl

class EditorPanel(QWidget):
    # Signals to communicate with MainWindow/Sidebar
    webapp_saved = pyqtSignal(object)
    webapp_deleted = pyqtSignal()
    webapp_changed = pyqtSignal(object)

    def __init__(self, browsers: List[Tuple[str, str]], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.browsers = browsers
        self.setObjectName("editorContainer")
        
        self.current_webapp: Optional[Webapp] = None
        self.current_filepath: Optional[str] = None
        self.custom_icon_path: Optional[str] = None
        self.is_modifying_userdata: bool = False
        self.is_modifying_class: bool = False
        
        self._fade_anim: Optional[QPropertyAnimation] = None
        self.init_ui()

    def animate_transition(self) -> None:
        """Plays a subtle, high-end opacity fade-in transition when switching forms."""
        if self._fade_anim and self._fade_anim.state() == QPropertyAnimation.State.Running:
            self._fade_anim.stop()
            
        effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        
        anim = QPropertyAnimation(effect, b"opacity", self)
        anim.setDuration(160)
        anim.setStartValue(0.35)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(lambda: self.setGraphicsEffect(None))
        self._fade_anim = anim
        anim.start()

    def init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(36, 28, 36, 32)
        layout.setSpacing(20)
        
        # --- HEADER / DISPLAY TITLE (Oriental Brutalism) ---
        header_container = QWidget()
        header_box = QVBoxLayout(header_container)
        header_box.setContentsMargins(0, 0, 0, 8)
        header_box.setSpacing(4)
        
        header_meta = QHBoxLayout()
        header_meta.setSpacing(8)
        
        tag_config = QLabel("SYS.EDITOR // 02")
        tag_config.setObjectName("technicalTag")
        header_meta.addWidget(tag_config)
        header_meta.addStretch()
        
        crosses = QLabel("+ + + +")
        crosses.setObjectName("crosshairDecor")
        header_meta.addWidget(crosses)
        header_box.addLayout(header_meta)
        
        self.header_title = QLabel(tr("editor.title_new"))
        self.header_title.setObjectName("titleLabel")
        header_box.addWidget(self.header_title)
        
        # Subtle horizontal hairline rule under display title
        hairline = QFrame()
        hairline.setFixedHeight(1)
        hairline.setStyleSheet("background-color: rgba(222, 223, 215, 0.08); border: none;")
        header_box.addWidget(hairline)
        
        layout.addWidget(header_container)
        
        # --- BENTO CARD 1: INFORMAÇÕES BÁSICAS ---
        card1, card1_layout = create_bento_card(tr("editor.card_basic"), hanko_symbol="設")
        
        form1 = QFormLayout()
        form1.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form1.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form1.setSpacing(12)
        
        self.input_name = QLineEdit()
        self.input_name.setPlaceholderText(tr("editor.name_placeholder"))
        self.input_name.textChanged.connect(self.on_name_changed)
        form1.addRow(create_field_label("APP.NAME:"), self.input_name)
        
        self.input_url = QLineEdit()
        self.input_url.setPlaceholderText("https://web.whatsapp.com")
        self.input_url.textChanged.connect(self.update_command_preview)
        form1.addRow(create_field_label("SITE.URL:"), self.input_url)
        
        self.combo_browser = QComboBox()
        for b_name, b_cmd in self.browsers:
            self.combo_browser.addItem(b_name, b_cmd)
        self.combo_browser.currentIndexChanged.connect(self.on_browser_changed)
        form1.addRow(create_field_label("BROWSER:"), self.combo_browser)
        
        self.form1 = form1
        self.combo_ssb = QComboBox()
        self.combo_ssb.currentIndexChanged.connect(self.on_ssb_changed)
        form1.addRow(create_field_label("FLOORP.APP:"), self.combo_ssb)

        self.lbl_floorp_help = QLabel()
        self.lbl_floorp_help.setWordWrap(True)
        self.lbl_floorp_help.setStyleSheet("color: #8A8A8A; font-size: 11px;")
        form1.addRow("", self.lbl_floorp_help)

        card1_layout.addLayout(form1)
        layout.addWidget(card1)
        
        # --- BENTO CARD 2: JANELA & ÍCONE ---
        card2, card2_layout = create_bento_card(tr("editor.card_window"), hanko_symbol="視")
        
        form2 = QFormLayout()
        form2.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form2.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form2.setSpacing(12)
        
        # Window Dimensions (W x H)
        dim_layout = QHBoxLayout()
        dim_layout.setSpacing(10)
        
        self.spin_width = QSpinBox()
        self.spin_width.setRange(100, 10000)
        self.spin_width.setValue(1024)
        self.spin_width.setFixedWidth(130)
        self.spin_width.valueChanged.connect(self.update_command_preview)
        
        x_label = QLabel("x")
        x_label.setObjectName("crosshairDecor")
        
        self.spin_height = QSpinBox()
        self.spin_height.setRange(100, 10000)
        self.spin_height.setValue(768)
        self.spin_height.setFixedWidth(130)
        self.spin_height.valueChanged.connect(self.update_command_preview)
        
        # Stylesheet padding does not reach the spin box's inner line edit, so indent the text here.
        for spin in (self.spin_width, self.spin_height):
            spin.findChild(QLineEdit).setTextMargins(10, 0, 0, 0)

        dim_layout.addWidget(self.spin_width)
        dim_layout.addWidget(x_label)
        dim_layout.addWidget(self.spin_height)
        dim_layout.addStretch()
        
        form2.addRow(create_field_label("WINDOW.SIZE:"), dim_layout)
        
        # Icon Section
        icon_field_layout = QHBoxLayout()
        icon_field_layout.setSpacing(12)
        
        self.input_icon = QLineEdit()
        self.input_icon.setPlaceholderText(tr("editor.icon_placeholder"))
        self.input_icon.textChanged.connect(self.on_icon_input_changed)
        icon_field_layout.addWidget(self.input_icon)
        
        self.btn_icon_preview = QPushButton()
        self.btn_icon_preview.setObjectName("iconPreviewButton")
        self.btn_icon_preview.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_icon_preview.setToolTip(tr("editor.icon_tooltip"))
        self.btn_icon_preview.clicked.connect(self.select_custom_icon)
        icon_field_layout.addWidget(self.btn_icon_preview)
        
        self.btn_icon_remove = QPushButton(tr("editor.icon_remove"))
        self.btn_icon_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_icon_remove.clicked.connect(self.remove_icon)
        icon_field_layout.addWidget(self.btn_icon_remove)
        
        form2.addRow(create_field_label("APP.ICON:"), icon_field_layout)
        
        card2_layout.addLayout(form2)
        layout.addWidget(card2)
        
        # --- BENTO CARD 3: ISOLAMENTO & AMBIENTE KDE ---
        card3, card3_layout = create_bento_card(tr("editor.card_isolation"), hanko_symbol="規")
        
        form3 = QFormLayout()
        form3.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form3.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form3.setSpacing(12)
        
        self.chk_isolated = QCheckBox(tr("editor.isolated"))
        self.chk_isolated.setChecked(True)
        self.chk_isolated.toggled.connect(self.on_isolated_toggled)
        form3.addRow(create_field_label("PROFILE.ISOLATION:"), self.chk_isolated)

        self.lbl_shared_warning = QLabel(tr("editor.shared_warning"))
        self.lbl_shared_warning.setObjectName("sharedProfileWarning")
        self.lbl_shared_warning.setWordWrap(True)
        self.lbl_shared_warning.setStyleSheet("color: #E63946; font-size: 11px;")
        self.lbl_shared_warning.setVisible(False)
        form3.addRow("", self.lbl_shared_warning)
        
        self.chk_video_fix = QCheckBox(tr("editor.video_fix"))
        self.chk_video_fix.setToolTip(tr("editor.video_fix_tooltip"))
        self.chk_video_fix.toggled.connect(lambda _checked: self.update_command_preview())
        form3.addRow(create_field_label("VIDEO.COMPAT:"), self.chk_video_fix)

        self.lbl_video_fix_help = QLabel(tr("editor.video_fix_help"))
        self.lbl_video_fix_help.setWordWrap(True)
        self.lbl_video_fix_help.setStyleSheet("color: #8A8A8A; font-size: 11px;")
        form3.addRow("", self.lbl_video_fix_help)

        self.input_userdata = QLineEdit()
        self.input_userdata.setPlaceholderText(tr("editor.auto"))
        self.input_userdata.textChanged.connect(self.on_userdata_edited)
        form3.addRow(create_field_label("PROFILE.PATH:"), self.input_userdata)
        
        self.input_class = QLineEdit()
        self.input_class.setPlaceholderText(tr("editor.auto_class"))
        self.input_class.textChanged.connect(self.on_class_edited)
        form3.addRow(create_field_label("WM_CLASS:"), self.input_class)
        
        card3_layout.addLayout(form3)
        self.card_isolation = card3
        layout.addWidget(card3)
        
        # --- BENTO CARD 4: COMANDO GERADO / EXECUÇÃO ---
        card4, card4_layout = create_bento_card(tr("editor.card_command"), hanko_symbol="執")
        
        cmd_wrapper = QWidget()
        cmd_wrapper.setObjectName("commandContainer")
        cmd_vbox = QVBoxLayout(cmd_wrapper)
        cmd_vbox.setContentsMargins(14, 12, 14, 12)
        cmd_vbox.setSpacing(6)
        
        prompt_row = QHBoxLayout()
        prompt_row.setSpacing(8)
        lbl_prompt = QLabel("$")
        lbl_prompt.setObjectName("commandTerminalPrompt")
        lbl_prompt.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        prompt_row.addWidget(lbl_prompt)
        
        self.lbl_cmd_preview = QLabel()
        self.lbl_cmd_preview.setObjectName("commandPreview")
        self.lbl_cmd_preview.setWordWrap(True)
        self.lbl_cmd_preview.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        prompt_row.addWidget(self.lbl_cmd_preview, 1)
        
        cmd_vbox.addLayout(prompt_row)
        card4_layout.addWidget(cmd_wrapper)
        layout.addWidget(card4)
        
        # --- ACTION BUTTONS BAR ---
        action_layout = QHBoxLayout()
        action_layout.setSpacing(12)
        action_layout.setContentsMargins(0, 10, 0, 10)
        
        self.btn_test = QPushButton(tr("editor.test"))
        self.btn_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_test.clicked.connect(self.test_run)
        action_layout.addWidget(self.btn_test)
        
        self.btn_save = QPushButton(tr("editor.save"))
        self.btn_save.setObjectName("btnPrimary")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_webapp)
        action_layout.addWidget(self.btn_save)
        
        self.btn_discard = QPushButton(tr("editor.discard"))
        self.btn_discard.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_discard.clicked.connect(self.discard_changes)
        self.btn_discard.setEnabled(False)
        action_layout.addWidget(self.btn_discard)
        
        action_layout.addStretch()
        
        self.btn_delete = QPushButton(tr("editor.delete"))
        self.btn_delete.setObjectName("btnDanger")
        self.btn_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_delete.clicked.connect(self.delete_webapp)
        self.btn_delete.setEnabled(False)
        action_layout.addWidget(self.btn_delete)
        
        layout.addLayout(action_layout)
        layout.addStretch()
        
        self.new_webapp()

    def is_floorp_selected(self) -> bool:
        return floorp.is_floorp(self.combo_browser.currentData() or "")

    def selected_ssb_id(self) -> str:
        ssb = self.combo_ssb.currentData()
        return ssb.id if ssb and self.is_floorp_selected() else ""

    def refresh_floorp_fields(self, webapp: Optional[Webapp] = None) -> None:
        """Shows the fields that apply to the selected browser and lists Floorp's webapps."""
        is_floorp = self.is_floorp_selected()
        self.form1.setRowVisible(self.combo_ssb, is_floorp)
        self.form1.setRowVisible(self.lbl_floorp_help, is_floorp)
        self.card_isolation.setVisible(not is_floorp)
        self.input_url.setReadOnly(is_floorp)

        self.combo_ssb.blockSignals(True)
        self.combo_ssb.clear()
        ssbs = floorp.list_ssbs(self.combo_browser.currentData()) if is_floorp else []
        if webapp and webapp.ssb_id and is_floorp:
            index = next((i for i, s in enumerate(ssbs)
                          if (s.id, s.profile) == (webapp.ssb_id, webapp.user_data_dir)), -1)
            if index < 0:
                # Uninstalled in Floorp since it was saved: keep it, so opening it changes nothing.
                ssbs.insert(0, floorp.FloorpSsb(webapp.ssb_id, webapp.name, webapp.url, webapp.user_data_dir))
                index = 0
        else:
            index = 0 if ssbs else -1
        for ssb in ssbs:
            self.combo_ssb.addItem(f"{ssb.name} ({os.path.basename(ssb.profile)})", ssb)
        self.combo_ssb.setCurrentIndex(index)
        self.combo_ssb.blockSignals(False)

        if is_floorp:
            self.lbl_floorp_help.setText(tr("editor.floorp_help" if ssbs else "editor.floorp_empty"))
            if not webapp:
                self.apply_selected_ssb()

    def apply_selected_ssb(self) -> None:
        ssb = self.combo_ssb.currentData()
        for field, value in ((self.input_url, ssb.url if ssb else ""),
                             (self.input_userdata, ssb.profile if ssb else "")):
            field.blockSignals(True)
            field.setText(value)
            field.blockSignals(False)
        if ssb and not self.input_name.text().strip():
            self.input_name.blockSignals(True)
            self.input_name.setText(ssb.name)
            self.input_name.blockSignals(False)

    def on_ssb_changed(self) -> None:
        self.apply_selected_ssb()
        self.update_command_preview()

    def on_isolated_toggled(self, checked: bool) -> None:
        self.input_userdata.setEnabled(checked)
        self.lbl_shared_warning.setVisible(not checked)
        self.update_command_preview()

    def load_webapp(self, webapp: Webapp) -> None:
        """Loads a webapp's configurations into the fields."""
        self.current_webapp = webapp
        self.current_filepath = webapp.filepath
        self.header_title.setText(tr("editor.title_edit", name=webapp.name.upper()))
        
        self.input_name.blockSignals(True)
        self.input_url.blockSignals(True)
        self.combo_browser.blockSignals(True)
        self.spin_width.blockSignals(True)
        self.spin_height.blockSignals(True)
        self.input_icon.blockSignals(True)
        self.chk_isolated.blockSignals(True)
        self.chk_video_fix.blockSignals(True)
        self.input_userdata.blockSignals(True)
        self.input_class.blockSignals(True)
        
        self.input_name.setText(webapp.name)
        self.input_url.setText(webapp.url)
        
        idx = self.combo_browser.findData(webapp.browser)
        if idx >= 0:
            self.combo_browser.setCurrentIndex(idx)
            
        self.spin_width.setValue(webapp.width)
        self.spin_height.setValue(webapp.height)
        self.input_icon.setText("" if webapp.icon == NO_ICON else webapp.icon)
        self.chk_isolated.setChecked(webapp.isolated_profile)
        self.chk_video_fix.setChecked(webapp.video_fix)
        self.input_userdata.setEnabled(webapp.isolated_profile)
        self.lbl_shared_warning.setVisible(not webapp.isolated_profile)
        
        expanded_ud = os.path.expandvars(os.path.expanduser(webapp.user_data_dir))
        self.input_userdata.setText(expanded_ud)
        self.input_class.setText(webapp.wm_class)
        
        self.custom_icon_path = webapp.icon if os.path.exists(webapp.icon) else None
        
        self.is_modifying_userdata = True
        self.is_modifying_class = True
        
        self.input_name.blockSignals(False)
        self.input_url.blockSignals(False)
        self.combo_browser.blockSignals(False)
        self.spin_width.blockSignals(False)
        self.spin_height.blockSignals(False)
        self.input_icon.blockSignals(False)
        self.chk_isolated.blockSignals(False)
        self.chk_video_fix.blockSignals(False)
        self.input_userdata.blockSignals(False)
        self.input_class.blockSignals(False)
        
        self.refresh_floorp_fields(webapp)
        self.update_icon_preview(webapp.icon)
        self.update_command_preview()
        
        self.btn_delete.setEnabled(True)
        self.btn_discard.setEnabled(webapp.is_dirty)
        self.animate_transition()

    def new_webapp(self) -> None:
        """Resets the editor layout back to a blank new webapp template."""
        self.current_filepath = None
        self.custom_icon_path = None
        self.current_webapp = Webapp(name="", url="", browser="", width=1024, height=768, isolated_profile=True)
        
        self.header_title.setText(tr("editor.title_new"))
        
        self.input_name.blockSignals(True)
        self.input_url.blockSignals(True)
        self.combo_browser.blockSignals(True)
        self.spin_width.blockSignals(True)
        self.spin_height.blockSignals(True)
        self.input_icon.blockSignals(True)
        self.chk_isolated.blockSignals(True)
        self.chk_video_fix.blockSignals(True)
        self.input_userdata.blockSignals(True)
        self.input_class.blockSignals(True)
        
        self.input_name.setText("")
        self.input_url.setText("")
        self.input_icon.setText("")
        self.chk_isolated.setChecked(True)
        self.chk_video_fix.setChecked(False)
        self.input_userdata.setEnabled(True)
        self.lbl_shared_warning.setVisible(False)
        self.input_userdata.setText("")
        self.input_class.setText("")
        
        if self.combo_browser.count() > 0:
            self.combo_browser.setCurrentIndex(0)
            
        self.is_modifying_userdata = False
        self.is_modifying_class = False
        
        self.input_name.blockSignals(False)
        self.input_url.blockSignals(False)
        self.combo_browser.blockSignals(False)
        self.spin_width.blockSignals(False)
        self.spin_height.blockSignals(False)
        self.input_icon.blockSignals(False)
        self.chk_isolated.blockSignals(False)
        self.chk_video_fix.blockSignals(False)
        self.input_userdata.blockSignals(False)
        self.input_class.blockSignals(False)
        
        self.refresh_floorp_fields()
        self.update_icon_preview("")
        self.update_command_preview()
        
        self.btn_delete.setEnabled(False)
        self.btn_discard.setEnabled(False)
        self.animate_transition()

    def on_name_changed(self) -> None:
        name = self.input_name.text()
        slug = re.sub(r'[^a-zA-Z0-9]', '_', name.lower())
        
        if not self.is_modifying_userdata and not self.is_floorp_selected():
            self.input_userdata.blockSignals(True)
            if slug:
                browser_cmd = self.combo_browser.currentData() or ""
                if "flatpak run" in browser_cmd:
                    parts = browser_cmd.split()
                    app_id = parts[2] if len(parts) >= 3 else "com.unknown.Browser"
                    user_data_base = os.path.expanduser(f"~/.var/app/{app_id}/config/webapps/")
                else:
                    user_data_base = DEFAULT_USER_DATA_BASE
                self.input_userdata.setText(os.path.join(user_data_base, slug))
            else:
                self.input_userdata.setText("")
            self.input_userdata.blockSignals(False)
            
        if not self.is_modifying_class:
            self.input_class.blockSignals(True)
            self.input_class.setText(slug)
            self.input_class.blockSignals(False)
            
        self.update_command_preview()

    def on_browser_changed(self) -> None:
        browser_cmd = self.combo_browser.currentData() or ""
        if self.current_webapp and not self.combo_browser.signalsBlocked():
            # The pinned profile belongs to the previous browser.
            self.current_webapp.profile_directory = ""
        was_floorp = self.input_url.isReadOnly()
        if was_floorp and not self.is_floorp_selected():
            # The path in the field is a Floorp profile, not a Chromium user data dir.
            self.is_modifying_userdata = False
        self.refresh_floorp_fields()
        slug = re.sub(r'[^a-zA-Z0-9]', '_', self.input_name.text().lower())
        
        if not self.is_modifying_userdata and not self.is_floorp_selected():
            self.input_userdata.blockSignals(True)
            if slug:
                if "flatpak run" in browser_cmd:
                    parts = browser_cmd.split()
                    app_id = parts[2] if len(parts) >= 3 else "com.unknown.Browser"
                    user_data_base = os.path.expanduser(f"~/.var/app/{app_id}/config/webapps/")
                else:
                    user_data_base = DEFAULT_USER_DATA_BASE
                self.input_userdata.setText(os.path.join(user_data_base, slug))
            else:
                self.input_userdata.setText("")
            self.input_userdata.blockSignals(False)
            
        self.update_command_preview()

    def on_userdata_edited(self) -> None:
        self.is_modifying_userdata = True
        self.update_command_preview()

    def on_class_edited(self) -> None:
        self.is_modifying_class = True
        self.update_command_preview()

    def on_icon_input_changed(self) -> None:
        icon_text = self.input_icon.text().strip()
        self.update_icon_preview(icon_text)
        self.sync_webapp_from_fields()

    def select_custom_icon(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self, tr("editor.icon_dialog"), "",
            f"{tr('editor.images')} (*.png *.svg *.jpg *.jpeg *.ico);;{tr('common.all_files')} (*)"
        )
        if file_path:
            self.custom_icon_path = file_path
            self.input_icon.setText(file_path)
            self.update_icon_preview(file_path)

    def remove_icon(self) -> None:
        """Clears the chosen icon, so the webapp falls back to the app logo."""
        self.custom_icon_path = None
        self.input_icon.setText("")

    def update_icon_preview(self, icon_path_or_name: str) -> None:
        pixmap = get_icon_pixmap(icon_path_or_name, 48)
                
        rounded = get_rounded_pixmap(pixmap, radius=6)
        self.btn_icon_preview.setIcon(QIcon(rounded))
        self.btn_icon_preview.setIconSize(QSize(26, 26))

    def get_profile_directory(self) -> str:
        if self.chk_isolated.isChecked():
            return ""
        pinned = self.current_webapp.profile_directory if self.current_webapp else ""
        return pinned or BrowserDetector.detect_last_used_profile(self.combo_browser.currentData() or "")

    def get_built_command(self) -> str:
        browser_cmd = self.combo_browser.currentData() or "google-chrome-stable"
        width = self.spin_width.value()
        height = self.spin_height.value()
        url = self.input_url.text().strip() or "https://..."
        user_data = self.input_userdata.text().strip()
        wm_class = self.input_class.text().strip()
        isolated = self.chk_isolated.isChecked()
        
        temp_app = Webapp(
            name="",
            url=url,
            browser=browser_cmd,
            width=width,
            height=height,
            user_data_dir=user_data,
            wm_class=wm_class,
            isolated_profile=isolated,
            profile_directory=self.get_profile_directory(),
            video_fix=self.chk_video_fix.isChecked(),
            ssb_id=self.selected_ssb_id()
        )
        if temp_app.is_floorp and not temp_app.ssb_id:
            return ""
        return temp_app.exec_line

    def update_command_preview(self) -> None:
        self.lbl_cmd_preview.setText(self.get_built_command())
        self.sync_webapp_from_fields()

    def sync_webapp_from_fields(self) -> None:
        if self.input_name.signalsBlocked():
            return
            
        if not self.current_webapp:
            return
            
        self.current_webapp.name = self.input_name.text().strip()
        self.current_webapp.url = self.input_url.text().strip()
        self.current_webapp.browser = self.combo_browser.currentData() or ""
        self.current_webapp.width = self.spin_width.value()
        self.current_webapp.height = self.spin_height.value()
        self.current_webapp.user_data_dir = self.input_userdata.text().strip()
        self.current_webapp.wm_class = self.input_class.text().strip()
        self.current_webapp.icon = self.input_icon.text().strip() or NO_ICON
        self.current_webapp.isolated_profile = self.chk_isolated.isChecked()
        self.current_webapp.video_fix = self.chk_video_fix.isChecked()
        self.current_webapp.ssb_id = self.selected_ssb_id()
        
        self.webapp_changed.emit(self.current_webapp)
        self.btn_discard.setEnabled(self.current_webapp.is_dirty)

    def discard_changes(self) -> None:
        if not self.current_webapp:
            return
            
        if self.current_webapp._saved_memento:
            self.current_webapp.restore(self.current_webapp._saved_memento)
            self.load_webapp(self.current_webapp)
        else:
            self.new_webapp()
            self.webapp_deleted.emit()

    def test_run(self) -> None:
        browser_cmd = self.combo_browser.currentData() or "google-chrome-stable"
        width = self.spin_width.value()
        height = self.spin_height.value()
        url = self.input_url.text().strip()
        user_data = self.input_userdata.text().strip()
        wm_class = self.input_class.text().strip()
        isolated = self.chk_isolated.isChecked()
        
        if not url or url == "https://...":
            QMessageBox.warning(self, tr("common.warning"), tr("editor.invalid_url"))
            return
        if self.is_floorp_selected() and not self.selected_ssb_id():
            QMessageBox.warning(self, tr("common.warning"), tr("editor.floorp_empty"))
            return
            
        if isolated:
            migrate_profile_if_needed(user_data)
        
        temp_app = Webapp(
            name="",
            url=url,
            browser=browser_cmd,
            width=width,
            height=height,
            user_data_dir=user_data,
            wm_class=wm_class,
            isolated_profile=isolated,
            profile_directory=self.get_profile_directory(),
            video_fix=self.chk_video_fix.isChecked(),
            ssb_id=self.selected_ssb_id()
        )
        
        try:
            args = shlex.split(temp_app.exec_line)
            subprocess.Popen(args, start_new_session=True)
        except Exception as e:
            QMessageBox.critical(self, tr("editor.launch_error_title"), tr("editor.launch_error", error=e))

    def save_webapp(self) -> None:
        name = self.input_name.text().strip()
        url = self.input_url.text().strip()
        browser_cmd = self.combo_browser.currentData()
        
        if self.is_floorp_selected() and not self.selected_ssb_id():
            QMessageBox.warning(self, tr("common.warning"), tr("editor.floorp_empty"))
            return
        if not name:
            QMessageBox.warning(self, tr("common.warning"), tr("editor.missing_name"))
            self.input_name.setFocus()
            return
        if not url or url == "https://...":
            QMessageBox.warning(self, tr("common.warning"), tr("editor.missing_url"))
            self.input_url.setFocus()
            return
        if not browser_cmd:
            QMessageBox.warning(self, tr("common.warning"), tr("editor.no_browser"))
            return

        width = self.spin_width.value()
        height = self.spin_height.value()
        user_data = self.input_userdata.text().strip()
        wm_class = self.input_class.text().strip()
        icon_input = self.input_icon.text().strip()
        isolated = self.chk_isolated.isChecked()

        if isolated:
            migrate_profile_if_needed(user_data)

        final_icon_value = icon_input
        if self.custom_icon_path == icon_input and os.path.exists(icon_input):
            app_slug = re.sub(r'[^a-zA-Z0-9]', '_', name.lower())
            ext = os.path.splitext(self.custom_icon_path)[1] or ".png"
            dest_name = f"webapp_{app_slug}{ext}"
            dest_path = os.path.join(ICONS_DIR, dest_name)
            
            if os.path.abspath(self.custom_icon_path) != os.path.abspath(dest_path):
                try:
                    shutil.copy2(self.custom_icon_path, dest_path)
                    final_icon_value = dest_path
                except Exception as e:
                    print(f"Error copying icon: {e}")
            else:
                final_icon_value = dest_path

        if not self.current_webapp:
            self.current_webapp = Webapp(
                name=name,
                url=url,
                browser=browser_cmd,
                width=width,
                height=height,
                user_data_dir=user_data,
                wm_class=wm_class,
                icon=final_icon_value,
                filepath=self.current_filepath or "",
                isolated_profile=isolated,
                video_fix=self.chk_video_fix.isChecked(),
                ssb_id=self.selected_ssb_id()
            )
        else:
            self.current_webapp.name = name
            self.current_webapp.url = url
            self.current_webapp.browser = browser_cmd
            self.current_webapp.width = width
            self.current_webapp.height = height
            self.current_webapp.user_data_dir = user_data
            self.current_webapp.wm_class = wm_class
            self.current_webapp.isolated_profile = isolated
            self.current_webapp.video_fix = self.chk_video_fix.isChecked()
            self.current_webapp.ssb_id = self.selected_ssb_id()
            
        if not self.current_filepath:
            self.current_webapp.filepath = DesktopManager.choose_new_filepath(self.current_webapp)
        else:
            self.current_webapp.filepath = self.current_filepath

        self.current_webapp.icon = final_icon_value or NO_ICON

        try:
            DesktopManager().create_entry(self.current_webapp)
            KWinRuleManager.add_rule(self.current_webapp)
            
            QMessageBox.information(self, tr("common.success"), tr("editor.saved", name=name))
            
            self.webapp_saved.emit(self.current_webapp)
            self.load_webapp(self.current_webapp)
        except Exception as e:
            QMessageBox.critical(self, tr("editor.save_error_title"), tr("editor.save_error", error=e))

    def delete_webapp(self) -> None:
        if not self.current_filepath:
            return
            
        name = self.input_name.text()
        confirm = QMessageBox.question(
            self, tr("editor.delete_title"),
            tr("editor.delete_confirm", name=name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                if self.current_webapp and self.current_webapp.icon and os.path.exists(self.current_webapp.icon) and ICONS_DIR in self.current_webapp.icon:
                    os.remove(self.current_webapp.icon)
                        
                desktop_file_basename = os.path.splitext(os.path.basename(self.current_filepath))[0]
                KWinRuleManager.remove_rule(desktop_file_basename)
                DesktopManager().delete_entry(self.current_filepath)
                
                QMessageBox.information(self, tr("common.success"), tr("editor.deleted", name=name))
                
                self.new_webapp()
                self.webapp_deleted.emit()
            except Exception as e:
                QMessageBox.critical(self, tr("editor.delete_error_title"), tr("editor.delete_error", error=e))
