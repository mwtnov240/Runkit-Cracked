"""raidpage - Raid Alarm page: alarm test/toggle + phone alert linking (ntfy / Discord webhook)."""
import time

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QCheckBox, QFrame,
)

import phone as phone_mod
from raid import clock, span

QSS = """
#RkPage { background: transparent; color: #E4E5E8; }
#RkPage QLabel { color: #E4E5E8; background: transparent; }
#RkPage QLabel#dim { color: #9AA0AA; }
#RkPage QLabel#good { color: #5BD68A; }
#RkPage QLabel#warn { color: #FFB340; }
#RkPage QLabel#bad { color: #FF8A8D; }
#RkPage QFrame#card { background: #17181D; border: 1px solid #30323A; border-radius: 8px; }
#RkPage QPushButton { background: #24262C; color: #E4E5E8; border: 1px solid #30323A; border-radius: 6px; padding: 5px 10px; }
#RkPage QPushButton:hover { background: #30323A; }
#RkPage QPushButton#primary { background: #FFC83D; color: #111216; border: none; font-weight: 600; }
#RkPage QLineEdit { background: #111216; color: #E4E5E8; border: 1px solid #30323A; border-radius: 5px; padding: 4px 6px; }
#RkPage QCheckBox { color: #E4E5E8; }
"""


class RaidPage(QWidget):
    subtabs = None

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("RkPage")
        self.setStyleSheet(QSS)
        self._build()
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 12)
        root.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel("Raid Alarm")
        title.setStyleSheet("font-size: 15px; font-weight: 700;")
        top.addWidget(title)
        sub = QLabel("Watches the minimap for the raid shield and alerts you on screen and on your phone.")
        sub.setObjectName("dim")
        top.addWidget(sub, 1)
        root.addLayout(top)

        # -- alarm card ------------------------------------------------
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)
        r1 = QHBoxLayout()
        self.alarm_chk = QCheckBox("Raid alarm on")
        self.alarm_chk.setChecked(bool(self.ctx.cfg.get("raid_watch", True)))
        self.alarm_chk.toggled.connect(self._toggle_alarm)
        r1.addWidget(self.alarm_chk)
        r1.addSpacing(12)
        b_test = QPushButton("Test alarm")
        b_test.setObjectName("primary")
        b_test.clicked.connect(self._test_alarm)
        r1.addWidget(b_test)
        r1.addStretch(1)
        lay.addLayout(r1)
        self.raid_status = QLabel("")
        lay.addWidget(self.raid_status)
        root.addWidget(card)

        # -- phone card -------------------------------------------------
        pcard = QFrame()
        pcard.setObjectName("card")
        pl = QVBoxLayout(pcard)
        pl.setContentsMargins(10, 8, 10, 8)
        pl.setSpacing(6)
        ph = QHBoxLayout()
        pt = QLabel("Phone alerts")
        pt.setStyleSheet("font-weight: 600;")
        ph.addWidget(pt)
        self.phone_status = QLabel("")
        self.phone_status.setObjectName("dim")
        ph.addWidget(self.phone_status, 1)
        b_ping = QPushButton("Send test alert")
        b_ping.clicked.connect(self._test_phone)
        ph.addWidget(b_ping)
        pl.addLayout(ph)

        # ntfy row
        nrow = QHBoxLayout()
        nrow.addWidget(QLabel("ntfy topic"))
        self.ntfy_edit = QLineEdit()
        self.ntfy_edit.setPlaceholderText("e.g. runkit-3f9a1c...")
        self.ntfy_edit.setText(str(self.ctx.cfg.get("phone_ntfy_topic", "") or ""))
        nrow.addWidget(self.ntfy_edit, 1)
        b_new = QPushButton("New")
        b_new.clicked.connect(self._new_topic)
        nrow.addWidget(b_new)
        b_save_n = QPushButton("Save + send code")
        b_save_n.clicked.connect(lambda: self._link_via("ntfy"))
        nrow.addWidget(b_save_n)
        b_un_n = QPushButton("Unlink")
        b_un_n.clicked.connect(lambda: self._unlink("ntfy"))
        nrow.addWidget(b_un_n)
        pl.addLayout(nrow)

        # discord row
        drow = QHBoxLayout()
        drow.addWidget(QLabel("Discord webhook"))
        self.disc_edit = QLineEdit()
        self.disc_edit.setPlaceholderText("https://discord.com/api/webhooks/...")
        self.disc_edit.setText(str(self.ctx.cfg.get("phone_discord_url", "") or ""))
        drow.addWidget(self.disc_edit, 1)
        b_save_d = QPushButton("Save + send code")
        b_save_d.clicked.connect(lambda: self._link_via("discord"))
        drow.addWidget(b_save_d)
        b_un_d = QPushButton("Unlink")
        b_un_d.clicked.connect(lambda: self._unlink("discord"))
        drow.addWidget(b_un_d)
        pl.addLayout(drow)

        # code row
        crow = QHBoxLayout()
        crow.addWidget(QLabel("Link code"))
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("Type the code your phone / webhook received")
        crow.addWidget(self.code_edit, 1)
        b_ok = QPushButton("Confirm code")
        b_ok.setObjectName("primary")
        b_ok.clicked.connect(self._confirm_code)
        crow.addWidget(b_ok)
        pl.addLayout(crow)

        self.note = QLabel("ntfy: install the ntfy app and subscribe to the topic. Discord: create a webhook in your private server. "
                           "The link code is sent to that channel; type it here to finish linking. "
                           "Discord-DM linking through the RUNKIT bot is not available in this build.")
        self.note.setObjectName("dim")
        self.note.setWordWrap(True)
        pl.addWidget(self.note)
        root.addWidget(pcard)
        root.addStretch(1)

    # -- actions ---------------------------------------------------------
    def _toggle_alarm(self, v):
        try:
            self.ctx.set("raid_watch", bool(v))
            if not hasattr(self.ctx, "raid_watch"):
                pass
        except Exception:
            pass
        try:
            self.ctx.cfg["raid_watch"] = bool(v)
        except Exception:
            pass
        self.refresh()

    def _test_alarm(self):
        try:
            self.ctx.raid_alert(True)
        except Exception:
            pass

    def _test_phone(self):
        try:
            self.ctx.phone_test()
        except Exception:
            pass

    def _new_topic(self):
        try:
            t = phone_mod.new_topic()
            self.ntfy_edit.setText(t)
            self.ctx.set("phone_ntfy_topic", t)
        except Exception:
            pass
        self.refresh()

    def _link_via(self, ch):
        try:
            if ch == "ntfy":
                t = self.ntfy_edit.text().strip()
                if not phone_mod.valid_topic(t):
                    self._hint("Topic must be 3-64 letters/numbers/-/_", "bad")
                    return
                self.ctx.set("phone_ntfy_topic", t)
            else:
                u = self.disc_edit.text().strip()
                if not phone_mod._valid_webhook(u):
                    self._hint("Paste a Discord webhook URL (https://discord.com/api/webhooks/...)", "bad")
                    return
                self.ctx.set("phone_discord_url", u)
            res = self.ctx.phone_link_send(ch)
            if res:
                self._hint("Link code sent to %s. Type the code below." % phone_mod.NAMES.get(ch, ch), "good")
        except Exception as e:
            self._hint("Link failed: %s" % e, "bad")
        self.refresh()

    def _confirm_code(self):
        try:
            text = self.code_edit.text().strip()
            if not text:
                self._hint("Type the link code first.", "warn")
                return
            res = self.ctx.phone_link_check(text)
            if res == "linked":
                self._hint("Phone linked.", "good")
                self.code_edit.setText("")
            elif res == "expired":
                self._hint("Code expired. Send a new one.", "bad")
            else:
                self._hint("Code did not match.", "bad")
        except Exception as e:
            self._hint("Link check failed: %s" % e, "bad")
        self.refresh()

    def _unlink(self, ch):
        try:
            self.ctx.phone_unlink(ch, tell=True)
            self._hint("Unlinked %s." % phone_mod.NAMES.get(ch, ch), "dim")
        except Exception:
            pass
        self.refresh()

    def _hint(self, text, kind="dim"):
        try:
            self.note.setObjectName(kind)
            self.note.setText(text)
            self.note.style().unpolish(self.note)
            self.note.style().polish(self.note)
        except Exception:
            pass

    # -- app / menu API --------------------------------------------------
    def refresh(self):
        try:
            raids = getattr(self.ctx, "raids", None)
            active = bool(getattr(raids, "active", False))
            cur = raids.current() if raids is not None and hasattr(raids, "current") else None
            if active and isinstance(cur, dict):
                self.raid_status.setText("RAID SHIELD UP since %s  (%s)" % (clock(cur.get("start")), span(time.time(), cur.get("start"))))
                self.raid_status.setObjectName("bad")
            else:
                on = bool(self.ctx.cfg.get("raid_watch", True))
                self.raid_status.setText("No raid detected  ·  alarm %s" % ("armed" if on else "off"))
                self.raid_status.setObjectName("good" if on else "dim")
            self.raid_status.style().unpolish(self.raid_status)
            self.raid_status.style().polish(self.raid_status)

            ph = getattr(self.ctx, "phone", None)
            ready = bool(ph.ready()) if ph is not None else False
            chans = []
            if phone_mod.link_key(self.ctx.cfg, "ntfy"):
                chans.append("ntfy")
            if phone_mod.link_key(self.ctx.cfg, "discord"):
                chans.append("Discord webhook")
            self.phone_status.setText(("linked: " + ", ".join(chans)) if chans else "not linked")
            self.phone_status.setObjectName("good" if chans else "dim")
            self.phone_status.style().unpolish(self.phone_status)
            self.phone_status.style().polish(self.phone_status)
        except Exception:
            pass

    def sync_find(self):
        return None
