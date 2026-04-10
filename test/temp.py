# const finalPayload = {
#       // 基础与环境
#       strategyId: selectedId.value,
#       strategyName: selectedName.value,
#       accountName: selectedAccount.value,
#       tradeCategory: tradeCategory.value,
#       futuresType: futuresType.value,
#       marginMode: marginMode.value,
#
#       // 核心配置
#       symbol: selectedSymbol.value,
#       gridMode: gridMode.value,
#       quantityMode: quantityMode.value,
#       priceUpper: priceUpper.value,
#       priceLower: priceLower.value,
#       gridCount: gridCount.value,
#       baseQuantity: baseQuantity.value,
#       leverage: leverage.value,
#       triggerPrice: triggerPrice.value,
#       takeProfit: takeProfit.value,
#       stopLoss: stopLoss.value,
#
#       // 预览计算的结果数据 (传回后端做最终校验/持久化)
#       previewData: calcResult.value,
#
#       // 时间戳
#       requestTime: new Date().toISOString()
#     };