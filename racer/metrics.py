"""Optional NVIDIA device-level telemetry. Driving never needs a CUDA runtime."""

from functools import lru_cache


@lru_cache(maxsize=1)
def _device():
    try:
        import pynvml as nv
    except (ImportError, OSError):
        return None
    try:
        nv.nvmlInit()
        return nv, nv.nvmlDeviceGetHandleByIndex(0)
    except nv.NVMLError:
        return None


def gpu_usage() -> str:
    device = _device()
    if device:
        nv, handle = device
        try:
            return f"GPU 0 {nv.nvmlDeviceGetUtilizationRates(handle).gpu}%      "
        except nv.NVMLError:
            pass
    return ""
