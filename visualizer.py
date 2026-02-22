import mplfinance as mpf
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patches as patches

def create_chart(df, zones, trade_setup, output_path="chart.png"):
    """
    Creates a candlestick chart with SNR/SND zones and trade markers.
    
    zones: list of dicts [{'type': 'SND', 'top': 1.23, 'bottom': 1.22, 'color': 'blue'}]
    trade_setup: dict {'type': 'Long', 'entry': 1.225, 'sl': 1.22, 'tp': 1.24}
    """
    if df.empty:
        return False
    
    # Ensure index is datetime
    df.index = pd.to_datetime(df.index)
    
    # Define style
    mc = mpf.make_marketcolors(up='g', down='r', inherit=True)
    s = mpf.make_mpf_style(marketcolors=mc, gridstyle='--', y_on_right=True)
    
    # Create the base plot
    fig, axlist = mpf.plot(
        df, type='candle', style=s, returnfig=True,
        figsize=(12, 8), title="Market Analysis",
        tight_layout=True
    )
    
    ax = axlist[0]
    
    # Add SNR/SND boxes
    for zone in zones:
        color = zone.get('color', 'gray')
        alpha = 0.2
        label = zone.get('type', 'Zone')
        
        # Create a rectangle patch
        # Rectangle((x, y), width, height)
        # We use large width to cover the whole chart
        rect = patches.Rectangle(
            (0, zone['bottom']), len(df), zone['top'] - zone['bottom'],
            linewidth=0, edgecolor=None, facecolor=color, alpha=alpha, transform=ax.get_yaxis_transform()
        )
        ax.add_patch(rect)
        ax.text(0.01, (zone['top'] + zone['bottom'])/2, label, transform=ax.get_yaxis_transform(), fontsize=10, color=color, fontweight='bold')

    # Add Trade Setup (Position Tool style)
    if trade_setup:
        entry = trade_setup['entry']
        sl = trade_setup['sl']
        tp = trade_setup['tp']
        t_type = trade_setup['type'].lower()
        
        # Entry Line
        ax.axhline(y=entry, color='gray', linestyle='-', linewidth=1)
        ax.text(len(df), entry, f" ENTRY: {entry}", color='gray', va='center')
        
        # TP/SL shading
        if t_type == "long":
            # Profit area (green)
            ax.add_patch(patches.Rectangle((0, entry), len(df), tp - entry, facecolor='green', alpha=0.1, transform=ax.get_yaxis_transform()))
            # Loss area (red)
            ax.add_patch(patches.Rectangle((0, sl), len(df), entry - sl, facecolor='red', alpha=0.1, transform=ax.get_yaxis_transform()))
            ax.axhline(y=tp, color='green', linestyle='--', linewidth=1)
            ax.axhline(y=sl, color='red', linestyle='--', linewidth=1)
        else:
            # Profit area (green)
            ax.add_patch(patches.Rectangle((0, tp), len(df), entry - tp, facecolor='green', alpha=0.1, transform=ax.get_yaxis_transform()))
            # Loss area (red)
            ax.add_patch(patches.Rectangle((0, entry), len(df), sl - entry, facecolor='red', alpha=0.1, transform=ax.get_yaxis_transform()))
            ax.axhline(y=tp, color='green', linestyle='--', linewidth=1)
            ax.axhline(y=sl, color='red', linestyle='--', linewidth=1)

    # Save
    plt.savefig(output_path, bbox_inches='tight', dpi=150)
    plt.close()
    return True

if __name__ == "__main__":
    # Test with dummy data
    import numpy as np
    dates = pd.date_range("2024-01-01", periods=50, freq="H")
    data = {
        'Open': np.linspace(1.22, 1.23, 50),
        'High': np.linspace(1.225, 1.235, 50),
        'Low': np.linspace(1.215, 1.225, 50),
        'Close': np.linspace(1.222, 1.232, 50),
    }
    test_df = pd.DataFrame(data, index=dates)
    
    test_zones = [
        {'type': 'SND', 'top': 1.24, 'bottom': 1.235, 'color': 'blue'},
        {'type': 'SNR', 'top': 1.22, 'bottom': 1.215, 'color': 'red'}
    ]
    test_setup = {'type': 'Long', 'entry': 1.225, 'sl': 1.22, 'tp': 1.24}
    
    create_chart(test_df, test_zones, test_setup, "test_chart.png")
    print("Test chart generated: test_chart.png")
