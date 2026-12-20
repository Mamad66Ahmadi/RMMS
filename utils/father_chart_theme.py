def style_father_chart(fig, title, *, white_background=False):
    plot_background = "#FFFFFF" if white_background else "#FAFDFB"
    fig.update_layout(
        title=dict(text=title, x=0.05, font=dict(size=19, color="#174D37")),
        paper_bgcolor="#FFFFFF" if white_background else "#EDF7F0",
        plot_bgcolor=plot_background,
        font=dict(color="#29483A"),
        height=450,
        margin=dict(l=50, r=20, t=65, b=30),
        bargap=0.24,
        showlegend=True,
        legend=dict(orientation="h", x=0, y=-0.24, yanchor="top", traceorder="normal"),
        hoverlabel=dict(bgcolor="#FFFFFF", font_color="#17392A"),
    )
    fig.update_xaxes(tickangle=-45, showgrid=False, automargin=True)
    fig.update_yaxes(gridcolor="#DDEBE1", zerolinecolor="#B8D2C1", rangemode="tozero")
    fig.update_traces(selector=dict(type="bar"), marker_line_color=plot_background, marker_line_width=0.5)
