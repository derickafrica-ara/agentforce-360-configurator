/**
 * Agentforce action: "Design with Claude". Takes the website's blueprint request, has Claude
 * design or change the architecture, saves it on Architecture_Blueprint__c and returns the
 * short chat reply. The website reads the full blueprint back from the record by key.
 */
public with sharing class DesignBlueprintAction {

    public class Input {
        @InvocableVariable(label='Request' description='The BLUEPRINT REQUEST text from the website, exactly as received' required=true)
        public String request;
    }

    public class Output {
        @InvocableVariable(label='Reply' description='What to say in chat, word for word')
        public String reply;
        @InvocableVariable(label='Blueprint key' description='The key the blueprint is saved under')
        public String blueprintKey;
        @InvocableVariable(label='Mode' description='CLAUDE when Claude designed it, FAILED when the callout failed')
        public String mode;
        @InvocableVariable(label='Error' description='Why the callout failed, for audit only')
        public String error;
    }

    @InvocableMethod(label='Design with Claude' description='Design or change an Agentforce 360 architecture blueprint from the interview answers, with Claude.' callout=true)
    public static List<Output> design(List<Input> inputs) {
        List<Output> out = new List<Output>();
        for (Input i : inputs) {
            BlueprintService.Result r = BlueprintService.run(i.request);
            Output o = new Output();
            o.reply = r.reply;
            o.blueprintKey = r.key;
            o.mode = r.mode;
            o.error = r.error;
            out.add(o);
        }
        return out;
    }
}
