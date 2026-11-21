for p in /home/user/blast-radius/sample/commits/*.patch; do id=$(basename $p .patch); [ -f ../labels/sample/$id.json ] || ./label.sh $p ../labels/sample/$id.json; done
