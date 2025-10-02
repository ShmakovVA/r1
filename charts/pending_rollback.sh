#!/bin/bash

# find release with status 'pending' 
release=$(helm ls --pending --short -n "$NAMESPACE" | grep -iE 'conference-bot-google-meet');

# this cycle necessary if we have several release with status 'pending'
for RELEASE in `echo $release`; do
# search condition for release with status 'pending'
if [[ ${#RELEASE} -gt 0 ]]
    then 
    # get number of last good deploy
    GOOD_REVISION=$(helm history "$RELEASE" -o json -n "$NAMESPACE" | jq '[.[] | select(.status == "deployed")] | max_by(.revision) | .revision')
    # condition for check exist or not number of last good deploy, if not exist script will be brake
    if [[ "${GOOD_REVISION}" == 'null' ]]
        then 
        echo "ERROR: We do not have any deployed releases, and we can not make rollback"
        echo "You should manual deleted this release: $RELEASE, and restart deploy"
        echo "show all release with 'pending' status"
        echo ""
        helm ls --pending --short -n "$NAMESPACE"
        exit 1; 
    fi 
echo ""
echo "Starting rollback release $RELEASE to last deployed revision $GOOD_REVISION in namespace $NAMESPACE"
echo ""
helm rollback --wait --timeout 500s "$RELEASE" "$GOOD_REVISION" -n "$NAMESPACE"  
echo "______________________________________"
fi ;
done