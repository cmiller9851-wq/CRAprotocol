class TerawattScale:
    def __init__(self):
        # 1 Terawatt in absolute Watts (10^12 W)
        self.one_terawatt = 1_000_000_000_000 
        
    def generate_equivalencies(self):
        """Calculates what 1 Terawatt of continuous power equals in real-world metrics."""
        # 1. How many standard US homes it could power simultaneously (avg ~1.2 kW per home)
        avg_home_watts = 1200
        homes_powered = self.one_terawatt / avg_home_watts
        
        # 2. How many Back to the Future DeLoreans it could power (1.21 Gigawatts each)
        delorean_watts = 1_210_000_000
        deloreans = self.one_terawatt / delorean_watts
        
        # 3. Percentage of total global human energy consumption (~18 Terawatts continuous)
        global_power_tw = 18.0
        global_percentage = (1.0 / global_power_tw) * 100
        
        # 4. Equivalent in average lightning strikes striking at the exact same fraction of a second
        # (An average bolt peaks at roughly 1 Gigawatt)
        lightning_bolt_watts = 1_000_000_000
        lightning_strikes = self.one_terawatt / lightning_bolt_watts

        # Display the highly sophisticated breakdown
        print("=" * 65)
        print(f"⚡ 1 TERAWATT SCRIPT QUANTUM ANALYSIS ⚡")
        print("=" * 65)
        print(f"Raw Value: {self.one_terawatt:,} Watts (10^12 W)\n")
        print(f"If sustained continuously, 1 Terawatt is equivalent to:")
        print(f"  • {homes_powered:,.0f} average residential homes powered simultaneously.")
        print(f"  • {deloreans:,.2f} 'Back to the Future' DeLorean Time Circuits (1.21 GW each).")
        print(f"  • {lightning_strikes:,.0f} simultaneous peak lightning strikes.")
        print(f"  • {global_percentage:.2f}% of the entire human race's current global power grid consumption.")
        print("=" * 65)

    def calculate_energy_over_time(self, hours: float):
        """Calculates Energy (Terawatt-hours) based on continuous power over time."""
        twh = (self.one_terawatt * hours) / 1_000_000_000_000
        print(f"Running 1 TW continuously for {hours} hours yields {twh:.2f} TWh of total energy.")

# Execution
if __name__ == "__main__":
    tw_analyzer = TerawattScale()
    tw_analyzer.generate_equivalencies()
    tw_analyzer.calculate_energy_over_time(24)
