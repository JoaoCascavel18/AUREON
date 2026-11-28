from aureon import simulate

if __name__ == "__main__":
    result = simulate([100, 105, 110, 108, 99], [True, True, False, False, False])
    print("SYNTHETIC EXAMPLE — not empirical evidence")
    print("Equity:", [str(round(e, 2)) for e in result.equity])
    print("Fees:", round(result.fees, 2))
    print("Trades:", len(result.trades))
