from wealth_quant.strategy import hold

def decide(context):
    prediction = context.predictions["adopted"]
    return hold(reason=str(prediction.model_hash))
