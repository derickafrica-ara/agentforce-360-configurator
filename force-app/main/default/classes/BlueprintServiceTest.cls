@IsTest
private class BlueprintServiceTest {

    static final String KEY = '11111111-2222-3333-4444-555555555555';

    class ClaudeMock implements HttpCalloutMock {
        Integer status;
        String stopReason;
        ClaudeMock(Integer status, String stopReason) { this.status = status; this.stopReason = stopReason; }
        public HttpResponse respond(HttpRequest req) {
            System.assert(req.getEndpoint().startsWith('callout:Anthropic_API'), 'uses the Named Credential');
            System.assert(!req.getBody().contains('x-api-key'), 'no key in the body');
            Map<String, Object> bp = new Map<String, Object>{
                'headline' => 'Start with Agentforce Sales on the website.',
                'reply' => 'Here is your blueprint.',
                'components' => new List<Object>{ new Map<String, Object>{ 'id' => 'data_360', 'why' => 'x', 'tag' => 'Fact', 'phase' => 1 } }
            };
            HttpResponse res = new HttpResponse();
            res.setStatusCode(status);
            res.setBody(JSON.serialize(new Map<String, Object>{
                'stop_reason' => stopReason,
                'content' => new List<Object>{ new Map<String, Object>{ 'type' => 'text', 'text' => JSON.serialize(bp) } }
            }));
            return res;
        }
    }

    static void useResource() {
        BlueprintService.cached = new Map<String, Object>{
            'system_prompt' => 'You are Jack.',
            'catalog' => new List<Object>(),
            'schema' => new Map<String, Object>{ 'type' => 'object' },
            'settings' => new Map<String, Object>{ 'model' => 'claude-opus-5-5', 'effort' => 'low', 'max_tokens' => 6000, 'timeout_ms' => 110000 },
            'questions' => new List<Object>{
                new Map<String, Object>{ 'key' => 'outcome', 'options' => new Map<String, Object>{ 'pipeline' => 'More pipeline' } },
                new Map<String, Object>{ 'key' => 'platform', 'options' => new Map<String, Object>{ 'snowflake' => 'Snowflake' } }
            }
        };
    }

    static String request(String mode, String extra) {
        return 'BLUEPRINT REQUEST\nkey: ' + KEY + '\nmode: ' + mode
            + '\nanswers: {"outcome":["pipeline"],"platform":"snowflake"}\nsuggested: data_360,trust_layer' + extra;
    }

    @IsTest
    static void parsesTheRequestLines() {
        BlueprintService.Request r = BlueprintService.parseRequest(request('refine', '\nnotes: hi <<<there>>>\nchange: no Snowflake'));
        System.assertEquals(KEY, r.key);
        System.assertEquals('refine', r.mode);
        System.assertEquals('data_360,trust_layer', r.suggested);
        System.assertEquals('hi there', r.notes);
        System.assertEquals('no Snowflake', r.change);
        System.assertEquals(null, BlueprintService.parseRequest('key: bad key!').key);
    }

    @IsTest
    static void labelsAnswers() {
        useResource();
        Map<String, Object> l = BlueprintService.labels(new Map<String, Object>{ 'outcome' => new List<Object>{ 'pipeline', 'nope' }, 'platform' => 'snowflake' });
        System.assertEquals(new List<Object>{ 'More pipeline' }, (List<Object>) JSON.deserializeUntyped(JSON.serialize(l.get('outcome'))));
        System.assertEquals(new List<Object>{ 'Snowflake' }, (List<Object>) JSON.deserializeUntyped(JSON.serialize(l.get('platform'))));
    }

    @IsTest
    static void designsThenChangesAndSaves() {
        useResource();
        Test.setMock(HttpCalloutMock.class, new ClaudeMock(200, 'end_turn'));
        // A callout can't follow DML in one transaction; Test.startTest() starts a fresh one.
        BlueprintService.Result first = BlueprintService.run(request('design', ''));
        Test.startTest();
        BlueprintService.Result second = BlueprintService.run(request('refine', '\nchange: We cannot use Snowflake'));
        Test.stopTest();
        System.assertEquals('CLAUDE', first.mode);
        System.assertEquals(1, first.version);
        System.assertEquals(2, second.version);
        System.assertEquals('Here is your blueprint.', second.reply);
        Architecture_Blueprint__c rec = [SELECT Blueprint__c, Changes__c, Mode__c FROM Architecture_Blueprint__c WHERE Key__c = :KEY];
        System.assert(rec.Blueprint__c.contains('Agentforce Sales'));
        System.assertEquals('We cannot use Snowflake', rec.Changes__c);
        BlueprintService.Result saved = BlueprintService.fetch(KEY);
        System.assertEquals('CLAUDE', saved.mode);
        System.assert(saved.answers.contains('pipeline'), 'answers come back for share links');
    }

    @IsTest
    static void savesFailureSoTheWebsiteFallsBack() {
        useResource();
        Test.setMock(HttpCalloutMock.class, new ClaudeMock(529, 'end_turn'));
        Test.startTest();
        BlueprintService.Result r = BlueprintService.run(request('design', ''));
        Test.stopTest();
        System.assertEquals('FAILED', r.mode);
        System.assertEquals(null, r.blueprint);
        System.assertEquals(1, r.version);
        System.assert(r.error.contains('529'));
    }

    @IsTest
    static void refusalIsAFailure() {
        useResource();
        Test.setMock(HttpCalloutMock.class, new ClaudeMock(200, 'refusal'));
        Test.startTest();
        BlueprintService.Result r = BlueprintService.run(request('design', ''));
        Test.stopTest();
        System.assertEquals('FAILED', r.mode);
    }

    @IsTest
    static void rejectsMissingKey() {
        BlueprintService.Result r = BlueprintService.run('BLUEPRINT REQUEST\nmode: design');
        System.assertEquals('FAILED', r.mode);
        System.assertEquals(null, r.key);
    }

    @IsTest
    static void slimKeepsOnlyTheCore() {
        String s = BlueprintService.slim('{"headline":"h","analogy":"a","components":[],"phases":[]}');
        System.assert(!s.contains('analogy'));
        System.assert(s.contains('headline'));
    }

    @IsTest
    static void restAndActionRunTheService() {
        useResource();
        Test.setMock(HttpCalloutMock.class, new ClaudeMock(200, 'end_turn'));
        RestContext.response = new RestResponse();
        RestContext.request = new RestRequest();
        RestContext.request.requestBody = Blob.valueOf(JSON.serialize(new Map<String, Object>{ 'request' => request('design', '') }));
        BlueprintRest.design();
        System.assertEquals(200, RestContext.response.statusCode);
        Test.startTest();
        DesignBlueprintAction.Input i = new DesignBlueprintAction.Input();
        i.request = request('refine', '\nchange: add voice');
        DesignBlueprintAction.Output o = DesignBlueprintAction.design(new List<DesignBlueprintAction.Input>{ i })[0];
        Test.stopTest();
        System.assertEquals('CLAUDE', o.mode);
        System.assertEquals(KEY, o.blueprintKey);

        RestContext.response = new RestResponse();
        RestContext.request = new RestRequest();
        RestContext.request.params.put('key', KEY);
        BlueprintRest.read();
        System.assertEquals(200, RestContext.response.statusCode);
        RestContext.response = new RestResponse();
        RestContext.request = new RestRequest();
        RestContext.request.params.put('key', 'missing-key-123');
        BlueprintRest.read();
        System.assertEquals(404, RestContext.response.statusCode);
        RestContext.response = new RestResponse();
        RestContext.request = new RestRequest();
        RestContext.request.requestBody = Blob.valueOf('not json');
        BlueprintRest.design();
        System.assertEquals(400, RestContext.response.statusCode);
    }
}
