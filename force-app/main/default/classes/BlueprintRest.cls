/**
 * For the website server (never the browser):
 *   POST /services/apexrest/blueprint {"request": "BLUEPRINT REQUEST ..."}  runs the service directly (backup path)
 *   GET  /services/apexrest/blueprint?key=...                               reads a saved blueprint back
 * The caller is the External Client App's run-as user (or the laptop's sf login), which needs
 * the Blueprint_Studio_Agent permission set.
 */
@RestResource(urlMapping='/blueprint')
global with sharing class BlueprintRest {

    @HttpGet
    global static void read() {
        RestResponse res = RestContext.response;
        res.addHeader('Content-Type', 'application/json');
        String key = RestContext.request.params.get('key');
        BlueprintService.Result r = String.isBlank(key) ? null : BlueprintService.fetch(key);
        if (r == null) {
            res.statusCode = 404;
            res.responseBody = Blob.valueOf(JSON.serialize(new Map<String, Object>{ 'error' => 'not found' }));
            return;
        }
        res.statusCode = 200;
        res.responseBody = Blob.valueOf(JSON.serialize(r));
    }

    @HttpPost
    global static void design() {
        RestResponse res = RestContext.response;
        res.addHeader('Content-Type', 'application/json');
        String request = '';
        try {
            Map<String, Object> body = (Map<String, Object>) JSON.deserializeUntyped(
                RestContext.request.requestBody == null ? '{}' : RestContext.request.requestBody.toString());
            request = body.get('request') == null ? '' : String.valueOf(body.get('request'));
        } catch (Exception e) {
            res.statusCode = 400;
            res.responseBody = Blob.valueOf(JSON.serialize(new Map<String, Object>{ 'error' => 'Body must be JSON with a request' }));
            return;
        }
        BlueprintService.Result r = BlueprintService.run(request);
        res.statusCode = r.key == null ? 400 : 200;
        res.responseBody = Blob.valueOf(JSON.serialize(r));
    }
}
