"""Clock alignment and interpolation of remote player snapshots."""

from collections import deque
import time

from pydraw.errors import InvalidArgumentError
from pydraw.location import Location

SMOOTH_SNAPSHOTS = 3    # render this many replication intervals behind the room
SMOOTH_HISTORY = 12     # enough room for jitter without unbounded pose retention
CLOCK_WINDOW = 15.0     # seconds per clock-offset sample window


class _Interpolation:
    """Track only the visual fields of remote players."""

    def __init__(self, cadence):
        # Fields of *other* players to blend between updates -- see smooth().
        self._smooth = ()
        self._smooth_angles = ()
        self._history = {}      # id -> deque[(server time, complete owner slice)]
        self.blend = {}        # id -> the values this frame, computed in _pump
        self._pending_pose_samples = None
        self._rebasing = set()  # ids whose timeline restarts at their next pose
        self._server_clock_offset = None
        self._clock_window_min = None
        self._clock_window_started = None
        self.delay = SMOOTH_SNAPSHOTS / cadence

    @property
    def enabled(self):
        return bool(self._smooth or self._smooth_angles)

    def configure(self, remote_ids, smooth=(), angles=()) -> None:
        smoothed = tuple(dict.fromkeys(self._smooth + tuple(smooth)))
        angled = tuple(dict.fromkeys(self._smooth_angles + tuple(angles)))

        both = set(smoothed) & set(angled)
        if both:
            raise InvalidArgumentError(
                f'Network: {", ".join(sorted(both))} cannot be smoothed both as a '
                f'number and as an angle -- a field is one or the other.')

        if (smoothed, angled) == (self._smooth, self._smooth_angles):
            return                          # nothing new; keep the timelines
        self._smooth, self._smooth_angles = smoothed, angled
        self.clear(remote_ids)

    def clear(self, remote_ids):
        """Rebase all visible players at their next sample."""
        self._history.clear()
        self.blend = {}
        if self._pending_pose_samples is not None:
            self._pending_pose_samples.clear()
        self._rebasing.update(remote_ids)

    def rebase(self, player):
        self.forget(player)
        self._rebasing.add(player)

    def begin_frame(self, arrived):
        received_at = time.perf_counter()
        observed_frames = set()
        for message in arrived:
            frame_number = getattr(message, '_frame_number', None)
            frame_at = getattr(message, '_frame_time', None)
            if frame_number not in observed_frames:
                self._observe_server_clock(frame_at, received_at)
                observed_frames.add(frame_number)
        self._pending_pose_samples = {}

    def finish_frame(self):
        self._commit_pose_samples()
        self._pending_pose_samples = None
        self._blend_others()

    def _observe_server_clock(self, sent_at, received_at) -> None:
        """Map the server's monotonic clock onto this process's clock."""
        if (not isinstance(sent_at, (int, float))
                or isinstance(sent_at, bool)):
            return
        candidate = received_at - sent_at

        # Windowed minima reject latency without ignoring clock drift forever.
        if self._clock_window_started is None:
            self._clock_window_started = received_at
        elif received_at - self._clock_window_started >= CLOCK_WINDOW:
            self._server_clock_offset = self._clock_window_min
            self._clock_window_min = None
            self._clock_window_started = received_at

        if (self._clock_window_min is None
                or candidate < self._clock_window_min):
            self._clock_window_min = candidate
        if (self._server_clock_offset is None
                or candidate < self._server_clock_offset):
            self._server_clock_offset = candidate

    def stage(self, pid: int, slice_: dict, sample_at, frame_number) -> None:
        if self._pending_pose_samples is None:
            self._remember(pid, slice_, sample_at)
            return
        # Group poses by their private transport-frame number.
        group = frame_number if frame_number is not None else 'this-pump'
        self._pending_pose_samples[(group, pid)] = (pid, slice_, sample_at)

    def _commit_pose_samples(self) -> None:
        for pid, slice_, sample_at in self._pending_pose_samples.values():
            self._remember(pid, slice_, sample_at)

    def _remember(self, pid: int, slice_: dict, sample_at=None) -> None:
        """Append one complete owner slice to a player's snapshot timeline."""
        if sample_at is None:
            return

        if pid in self._rebasing:
            # Seed teleports at the render cursor so motion resumes immediately.
            self._rebasing.discard(pid)
            at = sample_at if self._server_clock_offset is None else self._render_at()
            self._history[pid] = deque([(at, slice_)], maxlen=SMOOTH_HISTORY)
            return

        history = self._history.setdefault(pid, deque(maxlen=SMOOTH_HISTORY))
        if history and sample_at <= history[-1][0]:
            if sample_at == history[-1][0]:
                history[-1] = (sample_at, slice_)
            # Never rewind a timeline with a stale timestamp.
            return
        history.append((sample_at, slice_))

    def _blend_others(self) -> None:
        """Interpolate remote players on one delayed timeline."""
        render_at = self._render_at()
        self.blend = {}

        fields = tuple(dict.fromkeys(self._smooth + self._smooth_angles))
        angle_fields = set(self._smooth_angles)
        for pid, history in self._history.items():
            if not history:
                continue

            # Retain one sample before the render cursor.
            while len(history) > 2 and history[1][0] <= render_at:
                history.popleft()

            older_at, older = history[0]
            newer_at, newer = history[-1]
            if render_at <= older_at or len(history) == 1:
                newer_at, newer = older_at, older
                share = 0.0
            elif render_at >= newer_at:
                older_at, older = newer_at, newer
                share = 1.0
            else:
                for index in range(1, len(history)):
                    candidate_at, candidate = history[index]
                    if render_at <= candidate_at:
                        older_at, older = history[index - 1]
                        newer_at, newer = candidate_at, candidate
                        break
                span = newer_at - older_at
                share = ((render_at - older_at) / span) if span > 0 else 1.0

            blended = {}
            for field in fields:
                start, end = older.get(field), newer.get(field)
                if (isinstance(start, (int, float)) and not isinstance(start, bool)
                        and isinstance(end, (int, float)) and not isinstance(end, bool)):
                    if field in angle_fields:
                        delta = (end - start + 180) % 360 - 180
                        blended[field] = (start + delta * share) % 360
                    else:
                        blended[field] = start + (end - start) * share
                elif (field not in angle_fields
                        and isinstance(start, Location)
                        and isinstance(end, Location)):
                    blended[field] = Location(
                        start.x() + (end.x() - start.x()) * share,
                        start.y() + (end.y() - start.y()) * share,
                    )
                elif end is not None:
                    blended[field] = end          # nothing sensible to blend
            self.blend[pid] = blended

    def _render_at(self) -> float:
        """The moment on the server's timeline that this frame draws."""
        now = time.perf_counter()
        server_now = (
            now if self._server_clock_offset is None
            else now - self._server_clock_offset
        )
        return server_now - self.delay

    def forget(self, pid: int) -> None:
        self._rebasing.discard(pid)     # they have gone, not teleported
        self._history.pop(pid, None)
        self.blend.pop(pid, None)
        if self._pending_pose_samples is not None:
            for key, sample in tuple(self._pending_pose_samples.items()):
                if sample[0] == pid:
                    self._pending_pose_samples.pop(key)
