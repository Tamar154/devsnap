"""DevSnap's scalable brand mark: code brackets enclosing a voice pulse."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)


def brand_pixmap(size: int, device_pixel_ratio: float = 1.0) -> QPixmap:
    """Render the same mark sharply at any logical size or display scaling."""
    pixels = max(1, round(size * device_pixel_ratio))
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(pixels / 64, pixels / 64)

    # The violet tile is intentionally simple so the silhouette also works
    # in a 16-pixel native title-bar icon.
    gradient = QLinearGradient(QPointF(0, 0), QPointF(64, 64))
    gradient.setColorAt(0, QColor("#7061FF"))
    gradient.setColorAt(1, QColor("#4931C8"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(QRectF(1, 1, 62, 62), 15, 15)

    # Code brackets frame the mint-green voice waveform.
    pen = QPen(QColor("#F7F5FF"), 4.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    left = QPainterPath(QPointF(20, 20))
    left.lineTo(QPointF(10, 32))
    left.lineTo(QPointF(20, 44))
    right = QPainterPath(QPointF(44, 20))
    right.lineTo(QPointF(54, 32))
    right.lineTo(QPointF(44, 44))
    painter.drawPath(left)
    painter.drawPath(right)

    pen.setColor(QColor("#66FFAF"))
    pen.setWidthF(4.8)
    painter.setPen(pen)
    for x, half_height in ((25, 6), (32, 13), (39, 6)):
        painter.drawLine(
            QPointF(x, 32 - half_height),
            QPointF(x, 32 + half_height),
        )

    painter.end()
    pixmap.setDevicePixelRatio(device_pixel_ratio)
    return pixmap


def app_icon() -> QIcon:
    """Provide native window-icon sizes directly, without scaling a raster."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(brand_pixmap(size))
    return icon
