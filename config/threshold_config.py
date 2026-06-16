def get_temperature_thresholds():
    """
    Gets temperature thresholds from the user.

    Rules:
    - Optimal temperature must be lower than warning temperature.
    - Warning temperature must be lower than high temperature.
    - Values cannot be equal.
    - User can press Enter for all values to use defaults.
    """

    default_optimal = 28.0
    default_warning = 35.0
    default_high = 40.0

    print("Temperature Threshold Setup") #MG
    print("------------------------------------------") #MG
    print("You can press Enter for all values to use defaults.") #MG
    print("Default optimal temperature:", default_optimal, "°C") #MG
    print("Default warning temperature:", default_warning, "°C")
    print("Default high temperature:", default_high, "°C")
    print("------------------------------------------")

    while True:
        optimal_input = input("Enter optimal temperature threshold in °C: ")
        warning_input = input("Enter warning temperature threshold in °C: ")
        high_input = input("Enter high temperature threshold in °C: ")

        # If all are empty, use defaults
        if (
            optimal_input.strip() == ""
            and warning_input.strip() == ""
            and high_input.strip() == ""
        ):
            optimal_temp = default_optimal
            warning_temp = default_warning
            high_temp = default_high

            print("------------------------------------------")
            print("Default values selected.")
            print("Selected optimal threshold:", optimal_temp, "°C")
            print("Selected warning threshold:", warning_temp, "°C")
            print("Selected high threshold:", high_temp, "°C")
            print("------------------------------------------")

            return {
                "optimal_temp": optimal_temp,
                "warning_temp": warning_temp,
                "high_temp": high_temp
            }

        # If some are empty but not all, reject
        if (
            optimal_input.strip() == ""
            or warning_input.strip() == ""
            or high_input.strip() == ""
        ):
            print("------------------------------------------")
            print("Invalid input.")
            print("Please enter all three values, or press Enter for all to use defaults.")
            print("------------------------------------------")
            continue

        try:
            optimal_temp = float(optimal_input)
            warning_temp = float(warning_input)
            high_temp = float(high_input)

        except ValueError:
            print("------------------------------------------")
            print("Invalid input.")
            print("Please enter numeric values only.")
            print("Example: optimal = 26, warning = 30, high = 35")
            print("------------------------------------------")
            continue

        if optimal_temp < 0 or warning_temp < 0 or high_temp < 0:
            print("------------------------------------------")
            print("Invalid thresholds.")
            print("Temperature thresholds cannot be negative.")
            print("------------------------------------------")
            continue

        if optimal_temp == warning_temp or warning_temp == high_temp or optimal_temp == high_temp:
            print("------------------------------------------")
            print("Invalid thresholds.")
            print("Optimal, warning, and high temperatures must be different.")
            print("------------------------------------------")
            continue

        if not (optimal_temp < warning_temp < high_temp):
            print("------------------------------------------")
            print("Invalid thresholds.")
            print("The values must follow this order:")
            print("Optimal temperature < Warning temperature < High temperature")
            print("Please try again.")
            print("------------------------------------------")
            continue

        print("------------------------------------------")
        print("Selected optimal threshold:", optimal_temp, "°C")
        print("Selected warning threshold:", warning_temp, "°C")
        print("Selected high threshold:", high_temp, "°C")
        print("------------------------------------------")

        return {
            "optimal_temp": optimal_temp,
            "warning_temp": warning_temp,
            "high_temp": high_temp
        }