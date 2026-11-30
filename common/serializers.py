from rest_framework import serializers


class DateRangeSerializer(serializers.Serializer):
    start = serializers.DateField(required=False)
    end = serializers.DateField(required=False)

    def validate(self, attrs):
        if "start" in attrs and "end" in attrs and attrs["end"] < attrs["start"]:
            raise serializers.ValidationError({"end": "Must be on or after start."})
        return attrs


def date_range(params):
    serializer = DateRangeSerializer(data={
        field: params[field] for field in ("start", "end") if params.get(field)
    })
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data
