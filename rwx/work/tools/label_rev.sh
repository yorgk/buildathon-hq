for p in $(ls $1/*.patch | sort -r); do id=$(basename $p .patch); [ -f $2/$id.json ] || [ -f $2/$id.lock ] || { touch $2/$id.lock; ./label.sh $p $2/$id.json; rm -f $2/$id.lock; }; done
