from dataclasses import dataclass

BUSY = frozenset(('preparing','updating','inspecting','downloading'))

@dataclass
class ViewState:
    phase: str = 'idle'
    url: str = ''
    quality_index: int = 0
    audio_index: int = 0
    message: str = ''
    retry: str | None = None
    _resume: str = 'idle'

    @property
    def busy(self) -> bool:
        return self.phase in BUSY

    @property
    def can_download(self) -> bool:
        return not self.busy and self.retry != 'prepare'

    def begin(self, phase: str) -> bool:
        if self.busy: return False
        if phase in ('preparing','updating'):
            self._resume = self.phase if self.phase in ('idle','choosing','done') else 'idle'
        self.phase = phase
        self.message = ''
        self.retry = None
        return True

    def finish_update(self, warning: str = '') -> None:
        self.phase = self._resume
        self.message = warning
        self.retry = None

    def fail(self, message: str, retry: str) -> None:
        self.phase = 'error'
        self.message = message
        self.retry = retry
