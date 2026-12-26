#!/usr/bin/env python3
"""Offline Japanese-aesthetic SVG health badge generator for solo-ai-ops doctor."""

from __future__ import annotations

import html


def render_health_badge_svg(score: int, grade: str, label: str = "Poka-Yoke") -> str:
    """Render a self-contained offline SVG badge (zero external fonts or CDNs)."""
    palette = {
        "A": ("#2F5D50", "#E8F1EE"),
        "B": ("#3D6B5E", "#EDF4F1"),
        "C": ("#9E6324", "#FAF0E1"),
        "D": ("#A13D2D", "#FAEAE7"),
    }
    accent, bg_tint = palette.get(grade.upper(), ("#3D6B5E", "#EDF4F1"))
    safe_label = html.escape(label)
    value = html.escape(f"{score}/100 ({grade.upper()})")
    left_w = max(68, len(label) * 7 + 18)
    right_w = max(84, len(value) * 7 + 18)
    total_w = left_w + right_w
    left_cx = left_w / 2
    right_cx = left_w + right_w / 2

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="24" role="img" aria-label="{safe_label}: {value}">
  <title>{safe_label}: {value}</title>
  <rect width="{total_w}" height="24" rx="5" fill="#F8F6F1" stroke="#D8D2C7" stroke-width="1"/>
  <rect x="{left_w}" y="1" width="{right_w - 1}" height="22" rx="4" fill="{accent}"/>
  <rect x="{left_w}" y="1" width="6" height="22" fill="{accent}"/>
  <g font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" text-anchor="middle">
    <text x="{left_cx:.1f}" y="15.5" fill="#2C2A29" font-weight="600">{safe_label}</text>
    <text x="{right_cx:.1f}" y="15.5" fill="{bg_tint}" font-weight="700">{value}</text>
  </g>
</svg>
'''
