# ПУТЬ: cleaning_service/orders/scheduling.py
# КОНТЕКСТ: автоматическое расписание без ручного подтверждения —
# два заказа не должны пересекаться по времени на одну дату.

from datetime import time
from typing import Iterable

from products.models import Service

from .models import Order

# Рабочее окно и шаг слотов. Значения продублированы чипами времени на
# странице заказа (create_order.html строит сетку 08:00–20:00 шагом 30
# минут) — форма и эндпоинт обязаны держать те же границы, иначе crafted
# POST заказывает уборку хоть в 02:00.
WORK_DAY_START = time(8, 0)
WORK_DAY_END = time(20, 0)
SLOT_STEP_MINUTES = 30

# Заказы из initialize_order приходят без длительности (None/0 = «неизвестно»,
# а не «ноль минут»). Дефолт — минимум рабочего дня: без него конфликт
# проверялся бы по пустому интервалу и не блокировал бы ничего.
DEFAULT_BOOKING_MINUTES = 60


def resolve_duration(estimated: int | None, service: Service | None) -> int:
    """Длительность брони: оценка калькулятора → базовая длительность
    услуги → дефолт. На каждом шаге данных может не быть."""
    if estimated:
        return estimated
    base = service.base_duration_minutes if service else 0
    return base or DEFAULT_BOOKING_MINUTES


def order_duration(order: Order) -> int:
    """Длительность существующего заказа по той же цепочке fallback-ов."""
    return resolve_duration(order.estimated_duration_minutes, order.service)


def slot_is_booked(start: time, new_duration: int, intervals: Iterable[tuple[time, int]]) -> bool:
    """Конфликт новой брони [start, start+new_duration) с занятыми
    интервалами [t, t+d). Полуоткрытые: стык в общей точке — не конфликт
    (уборка «до 10:00» не мешает заказу «с 10:00»). Считаем минутами от
    полуночи: старты всегда внутри рабочего окна, а конец может уйти за
    24:00 — без заворота на следующие сутки это остаётся корректным."""
    new_start = start.hour * 60 + start.minute
    new_end = new_start + new_duration
    for booked_start, booked_duration in intervals:
        booked_start_m = booked_start.hour * 60 + booked_start.minute
        if new_start < booked_start_m + booked_duration and booked_start_m < new_end:
            return True
    return False
