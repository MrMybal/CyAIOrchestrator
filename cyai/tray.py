"""Windows notification-area lifetime, using pywebview's WinForms thread."""

from .i18n import language, translate


class WindowsTray:
    def __init__(self, window, runtime):
        self.window, self.runtime = window, runtime
        self.icon = self.menu = None
        self.quitting = False

    def install(self):
        self.window.events.shown.wait()
        from System import Action
        self.window.native.Invoke(Action(self._install))

    def _install(self):
        from System import EventHandler
        from System.Drawing import Icon
        from pathlib import Path
        from System.Windows.Forms import NotifyIcon, ContextMenuStrip
        self.menu = ContextMenuStrip()
        self.open_item = self.menu.Items.Add('', None, EventHandler(self.open))
        self.update_item = self.menu.Items.Add('', None, EventHandler(self.updates))
        self.quit_item = self.menu.Items.Add('', None, EventHandler(self.quit))
        self.menu.Opening += lambda *_: self.localise()
        self.localise()
        self.icon = NotifyIcon()
        self.brand_icon = Icon(str(Path(__file__).parent / 'web' / 'cyai-logo.ico'))
        self.icon.Icon = self.brand_icon
        self.window.native.Icon = self.brand_icon
        self.icon.Text = 'CyAI Orchestrator'
        self.icon.ContextMenuStrip = self.menu
        self.icon.DoubleClick += self.open
        self.window.native.FormClosing += self.on_closing
        self.window.native.FormClosed += self.dispose
        self.icon.Visible = True
        from .updates import client
        client().notify=self.notify_update
        self.icon.BalloonTipClicked += self.updates
        client().announce()

    def localise(self):
        locale = language(self.runtime.config)
        self.open_item.Text = translate('Ouvrir CyAI Orchestrator', locale)
        self.quit_item.Text = translate('Quitter', locale)
        self.update_item.Text = translate('Rechercher des mises à jour', locale)

    def on_closing(self, sender, args):
        # A Windows shutdown must never be cancelled by close-to-tray.
        from .updates import client
        if not self.quitting and client().window_running() and str(args.CloseReason) == 'UserClosing':
            args.Cancel = True
            self.quit()
            return
        if not self.quitting and self.icon is not None and str(args.CloseReason) == 'UserClosing':
            args.Cancel = True
            self.window.native.Hide()

    def open(self, *_):
        from System.Windows.Forms import FormWindowState
        form = self.window.native
        if form.WindowState == FormWindowState.Minimized:
            form.WindowState = FormWindowState.Normal
        form.Show()
        form.Activate()

    def notify_update(self, result):
        from System import Action
        from System.Windows.Forms import ToolTipIcon
        def show():
            if self.icon is not None:
                self.icon.ShowBalloonTip(6000,'CyAI Orchestrator',translate('Une mise à jour est disponible. Cliquez pour ouvrir CyInstaller.',language(self.runtime.config)),ToolTipIcon.Info)
        self.window.native.BeginInvoke(Action(show))

    def updates(self, *_):
        try:
            from .updates import client
            client().show_window()
        except Exception as error:
            from System.Windows.Forms import MessageBox
            MessageBox.Show(self.window.native,str(error),'CyInstaller')

    def quit(self, *_):
        from System.Windows.Forms import MessageBox, MessageBoxButtons, MessageBoxIcon, DialogResult
        engine = self.runtime.engine
        if engine:
            active = self.runtime.store.rows("SELECT id FROM missions WHERE status IN ('queued','running','awaiting_approval')")
            if active and MessageBox.Show(self.window.native,
                translate('Des missions sont en cours. Quitter les interrompra. Quitter quand même ?', language(self.runtime.config)),
                'CyAI Orchestrator', MessageBoxButtons.YesNo, MessageBoxIcon.Warning) != DialogResult.Yes:
                return
        if getattr(self,'saving_before_close',False):return
        self.saving_before_close=True
        # evaluate_js waits for the WebView worker: never block the WinForms thread.
        def save_then_close():
            from System import Action
            from .updates import client
            try:
                can_close=self.window.evaluate_js("typeof prepareForApplicationClose==='function' ? prepareForApplicationClose() : true")
                if can_close is False:
                    self.saving_before_close=False
                    def needs_save():
                        from System.Windows.Forms import MessageBox
                        self.open()
                        MessageBox.Show(self.window.native,translate('Enregistrez et fermez les éditeurs ouverts avant de quitter.',language(self.runtime.config)),'CyAI Orchestrator')
                    self.window.native.BeginInvoke(Action(needs_save))
                    return
            except Exception:
                if client().window_running():
                    self.saving_before_close=False
                    return
            def finish():
                self.quitting=True
                import webview
                for window in list(webview.windows):
                    if window is not self.window:window.destroy()
                self.window.native.Close()
            self.window.native.BeginInvoke(Action(finish))
        import threading
        threading.Thread(target=save_then_close,daemon=True).start()

    def dispose(self, *_):
        if self.icon is not None:
            self.icon.Visible = False
            self.icon.Dispose()
            self.icon = None
        if self.menu is not None:
            self.menu.Dispose()
            self.menu = None
        if getattr(self, 'brand_icon', None) is not None:
            self.brand_icon.Dispose()
            self.brand_icon = None
