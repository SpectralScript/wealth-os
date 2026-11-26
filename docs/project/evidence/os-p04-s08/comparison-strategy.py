from wealth_quant.strategy import Context, Decision, quantities

def decide(context: Context) -> Decision:
    return quantities({"600000.SH": int(context.params["target_shares"])})
