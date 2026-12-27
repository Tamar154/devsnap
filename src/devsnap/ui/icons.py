"""Small, theme-colored filter glyphs drawn with Qt, without external assets."""

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor, QFontMetrics, QIcon, QPaintEvent, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QCheckBox

from devsnap.entities import NoteCategory, NotePriority


from devsnap.ui.theme import (
    CATEGORY_COLORS, CATEGORY_SELECTED_COLORS, PRIORITY_COLORS, PRIORITY_SELECTED_COLORS,
)


def category_icon(category: NoteCategory, size: int = 18) -> QIcon:
    icon = QIcon()
    normal = _category_pixmap(category, size, CATEGORY_COLORS[category])
    selected = _category_pixmap(category, size, CATEGORY_SELECTED_COLORS[category])
    icon.addPixmap(normal, QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(selected, QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(normal, QIcon.Mode.Active, QIcon.State.Off)
    icon.addPixmap(selected, QIcon.Mode.Active, QIcon.State.On)
    return icon


def _category_pixmap(category: NoteCategory, size: int, color: str) -> QPixmap:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 9, size / 9)
    pen = QPen(QColor(color), 1.35)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    def line(x1: float, y1: float, x2: float, y2: float) -> None:
        painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def path(points: list[tuple[float, float]]) -> None:
        shape = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            shape.lineTo(QPointF(*point))
        painter.drawPath(shape)

    if category is NoteCategory.BUG:
        painter.drawRoundedRect(QRectF(5.5, 5, 7, 11), 3, 3)
        line(9, 6, 9, 15)
        line(7, 5, 5, 2.5)
        line(11, 5, 13, 2.5)
        for y in (7.5, 10.5, 13.5):
            line(5.5, y, 2.5, y - 1)
            line(12.5, y, 15.5, y - 1)
    elif category is NoteCategory.EDGE_CASE:
        path([(9, 2.5), (1.8, 15), (16.2, 15), (9, 2.5)])
        line(9, 7, 9, 10)
        line(9, 12.5, 9, 12.7)
    elif category is NoteCategory.IDEA:
        bulb = QPainterPath(QPointF(6, 12.5))
        bulb.cubicTo(6, 11, 3.8, 9.5, 3.8, 7.1)
        bulb.cubicTo(3.8, 0.9, 14.2, 0.9, 14.2, 7.1)
        bulb.cubicTo(14.2, 9.5, 12, 11, 12, 12.5)
        bulb.closeSubpath()
        painter.drawPath(bulb)
        line(7, 15, 11, 15)
    elif category is NoteCategory.TASK:
        painter.drawRoundedRect(QRectF(2.8, 3, 12.4, 12.4), 2, 2)
        path([(5.5, 9), (8, 11.5), (12.7, 6.5)])
    else:
        painter.drawEllipse(QRectF(2, 2, 14, 14))
        question = QPainterPath(QPointF(6.5, 6.5))
        question.cubicTo(7, 3.6, 12.5, 4.2, 11.2, 7.4)
        question.cubicTo(10.7, 8.5, 9, 8.5, 9, 10.6)
        painter.drawPath(question)
        line(9, 13, 9, 13.2)

    painter.end()
    pixmap.setDevicePixelRatio(2)
    return pixmap


def priority_icon(priority: NotePriority, size: int = 18) -> QIcon:
    """Use both shape and color so priority stays clear without color vision."""
    icon = QIcon()
    normal = _priority_pixmap(priority, size, PRIORITY_COLORS[priority])
    selected = _priority_pixmap(priority, size, PRIORITY_SELECTED_COLORS[priority])
    for mode in (QIcon.Mode.Normal, QIcon.Mode.Active):
        icon.addPixmap(normal, mode, QIcon.State.Off)
        icon.addPixmap(selected, mode, QIcon.State.On)
    return icon


def _priority_pixmap(priority: NotePriority, size: int, color: str) -> QPixmap:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 9, size / 9)
    pen = QPen(QColor(color), 1.7)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    if priority is NotePriority.MEDIUM:
        for y in (6.5, 11.5):
            painter.drawLine(QPointF(4, y), QPointF(14, y))
    elif priority is NotePriority.HIGH:
        for y in (3.5, 9):
            path = QPainterPath(QPointF(3.5, y + 4.5))
            path.lineTo(QPointF(9, y))
            path.lineTo(QPointF(14.5, y + 4.5))
            painter.drawPath(path)
    else:
        path = QPainterPath(QPointF(3.5, 6.5))
        path.lineTo(QPointF(9, 12))
        path.lineTo(QPointF(14.5, 6.5))
        painter.drawPath(path)

    painter.end()
    pixmap.setDevicePixelRatio(2)
    return pixmap


def plus_icon(size: int = 16) -> QIcon:
    """A centered plus independent of font glyph metrics."""
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2, 2)
    pen = QPen(QColor("#d1c7f7"), 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    center = size / 2
    arm = size * 0.28
    painter.drawLine(QPointF(center - arm, center), QPointF(center + arm, center))
    painter.drawLine(QPointF(center, center - arm), QPointF(center, center + arm))
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


class NoteCheckBox(QCheckBox):
    """A real checkbox with a dark-theme indicator and optional label."""

    def __init__(self, text: str = "") -> None:
        super().__init__(text)
        if not text:
            self.setFixedSize(20, 20)

    def sizeHint(self) -> QSize:
        if not self.text():
            return QSize(20, 20)
        metrics = QFontMetrics(self.font())
        return QSize(26 + metrics.horizontalAdvance(self.text()), max(20, metrics.height() + 4))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def hitButton(self, pos: QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        checked = self.isChecked()
        enabled = self.isEnabled()
        stroke = "#A49AFF" if checked or self.underMouse() or self.hasFocus() else "#494b60"
        fill = CATEGORY_COLORS[NoteCategory.BUG] if checked else "#191b24"
        if not enabled:
            stroke, fill = "#41424e", "#33333e"

        # Center the indicator vertically even when the label has a taller font.
        top = (self.height() - 16) / 2
        painter.save()
        painter.translate(0, top - 2)
        painter.setPen(QPen(QColor(stroke), 1.2))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(QRectF(2, 2, 16, 16), 4, 4)
        if checked:
            pen = QPen(QColor("#171421" if enabled else "#9c9aab"), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            tick = QPainterPath(QPointF(6, 10))
            tick.lineTo(QPointF(9, 13))
            tick.lineTo(QPointF(14, 7))
            painter.drawPath(tick)
        painter.restore()

        if self.text():
            painter.setFont(self.font())
            painter.setPen(QColor("#aeb8c7" if enabled else "#6c7684"))
            painter.drawText(
                QRectF(25, 0, self.width() - 25, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )
        painter.end()
