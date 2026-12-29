"""Theme-aware Matplotlib chart canvases for the Dashboard."""

from __future__ import annotations

from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from services.branding_service import ThemeTokens


class SalesAreaChart(FigureCanvasQTAgg):
    """Smooth area/line chart displaying weekly or monthly sales totals."""

    def __init__(self, parent: Any = None) -> None:
        self.fig = Figure(figsize=(5.6, 2.7), dpi=100)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)

    def update_chart(
        self,
        labels: list[str],
        values: list[float],
        tokens: ThemeTokens,
        currency: str = "$",
    ) -> None:
        self.ax.clear()
        self.fig.patch.set_facecolor(tokens.card_bg)
        self.ax.set_facecolor(tokens.card_bg)

        x = list(range(len(labels)))
        y = values if values else [0.0]
        if not x:
            x = [0]
            labels = ["Today"]

        self.ax.plot(
            x,
            y,
            color=tokens.primary,
            linewidth=2.4,
            marker="o",
            markersize=6,
            markerfacecolor=tokens.card_bg,
            markeredgecolor=tokens.primary,
            markeredgewidth=2.2,
            zorder=4,
        )
        self.ax.fill_between(x, y, color=tokens.primary, alpha=0.16, zorder=2)

        self.ax.grid(axis="y", color=tokens.border, linestyle="-", linewidth=0.8, alpha=0.8, zorder=1)
        self.ax.set_axisbelow(True)

        for spine in ("top", "right"):
            self.ax.spines[spine].set_visible(False)
        for spine in ("left", "bottom"):
            self.ax.spines[spine].set_color(tokens.border)
            self.ax.spines[spine].set_linewidth(0.9)

        step = max(1, len(labels) // 7)
        tick_pos = x[::step]
        tick_lbl = labels[::step]
        self.ax.set_xticks(tick_pos)
        self.ax.set_xticklabels(tick_lbl, fontsize=9, color=tokens.text_muted)
        self.ax.tick_params(axis="y", colors=tokens.text_muted, labelsize=9)
        self.ax.set_ylabel(f"Sales ({currency})", fontsize=9, color=tokens.text_muted)

        max_y = max(y) if y else 10.0
        self.ax.set_ylim(bottom=0, top=max(max_y * 1.22, 10.0))
        self.fig.tight_layout(pad=1.0)
        self.draw()


class CategoryDonutChart(FigureCanvasQTAgg):
    """Donut chart showing product distribution by category with center total."""

    def __init__(self, parent: Any = None) -> None:
        self.fig = Figure(figsize=(4.4, 2.7), dpi=100)
        self.ax = self.fig.add_subplot(111)
        super().__init__(self.fig)
        self.setParent(parent)

    def update_chart(self, items: list[dict[str, Any]], tokens: ThemeTokens) -> None:
        self.ax.clear()
        self.fig.patch.set_facecolor(tokens.card_bg)
        self.ax.set_facecolor(tokens.card_bg)

        non_zero = [i for i in items if int(i["product_count"]) > 0]
        total = sum(int(i["product_count"]) for i in non_zero)

        if not non_zero:
            self.ax.text(
                0.5,
                0.5,
                "No product data",
                ha="center",
                va="center",
                fontsize=11,
                color=tokens.text_muted,
                transform=self.ax.transAxes,
            )
            self.ax.axis("off")
            self.draw()
            return

        sizes = [int(i["product_count"]) for i in non_zero]
        palette = tokens.chart_palette
        colors = [palette[idx % len(palette)] for idx in range(len(non_zero))]

        wedges, _ = self.ax.pie(
            sizes,
            colors=colors,
            startangle=90,
            counterclock=False,
            wedgeprops={"width": 0.38, "edgecolor": tokens.card_bg, "linewidth": 2.2},
            radius=0.95,
        )
        self.ax.text(
            0,
            0.08,
            str(total),
            ha="center",
            va="center",
            fontsize=17,
            fontweight="bold",
            color=tokens.text_primary,
        )
        self.ax.text(
            0,
            -0.18,
            "Products",
            ha="center",
            va="center",
            fontsize=9,
            color=tokens.text_muted,
        )

        legend_labels = [
            f"{i['category_name']}  ({i['product_count']} · {i['percentage']}%)"
            for i in non_zero
        ]
        leg = self.ax.legend(
            wedges,
            legend_labels,
            loc="center left",
            bbox_to_anchor=(0.98, 0.5),
            frameon=False,
            fontsize=8.5,
        )
        for text in leg.get_texts():
            text.set_color(tokens.text_secondary)

        self.ax.set_aspect("equal")
        self.fig.subplots_adjust(left=0.02, right=0.52, top=0.96, bottom=0.04)
        self.draw()
