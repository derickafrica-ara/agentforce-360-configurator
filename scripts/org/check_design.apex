// One live design from Apex through the Anthropic_API Named Credential (make org-check).
String key = 'check-' + String.valueOf(Datetime.now().getTime());
BlueprintService.Result r = BlueprintService.run(
    'BLUEPRINT REQUEST\nkey: ' + key + '\nmode: design\n'
    + 'answers: {"outcome":["pipeline"],"channels":["website"],"platform":"snowflake","identity":"some_dupes","trust":["pii"],"models":"claude","timeline":"pilot"}\n'
    + 'suggested: agent_builder,trust_layer,data_360,identity_resolution,model_claude,agentforce_sales,web_sdr,zero_copy,warehouse');
System.debug(LoggingLevel.ERROR, 'BLUEPRINT CHECK mode=' + r.mode + ' version=' + r.version + ' error=' + r.error);
System.debug(LoggingLevel.ERROR, 'BLUEPRINT CHECK reply=' + r.reply);
