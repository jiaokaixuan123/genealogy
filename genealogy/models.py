from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Genealogy(models.Model):
    title = models.CharField(max_length=128)
    surname = models.CharField(max_length=64)
    compiled_at = models.DateField()
    creator = models.ForeignKey(User, on_delete=models.CASCADE, related_name="created_genealogies")
    collaborators = models.ManyToManyField(
        User,
        through="GenealogyCollaborator",
        through_fields=("genealogy", "user"),
        related_name="collaborative_genealogies",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title}（{self.surname}）"


class GenealogyCollaborator(models.Model):
    genealogy = models.ForeignKey(Genealogy, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    invited_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="sent_genealogy_invites")
    role = models.CharField(max_length=32, default="editor")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["genealogy", "user"], name="uq_genealogy_collaborator"),
        ]

    def __str__(self):
        return f"{self.user.username} -> {self.genealogy.title}"


class Member(models.Model):
    class Gender(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"
        OTHER = "U", "Unknown"

    genealogy = models.ForeignKey(Genealogy, on_delete=models.CASCADE, related_name="members")
    name = models.CharField(max_length=128)
    gender = models.CharField(max_length=1, choices=Gender.choices, default=Gender.OTHER)
    birth_year = models.IntegerField(null=True, blank=True)
    death_year = models.IntegerField(null=True, blank=True)
    bio = models.TextField(blank=True)
    generation = models.IntegerField(default=1)
    father = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="father_children",
    )
    mother = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="mother_children",
    )
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(check=Q(generation__gte=1), name="ck_member_generation_positive"),
            models.CheckConstraint(
                check=Q(death_year__isnull=True) | Q(birth_year__isnull=True) | Q(death_year__gte=F("birth_year")),
                name="ck_member_birth_death_order",
            ),
            models.CheckConstraint(check=~Q(father=F("id")), name="ck_member_father_not_self"),
            models.CheckConstraint(check=~Q(mother=F("id")), name="ck_member_mother_not_self"),
        ]
        indexes = [
            models.Index(fields=["genealogy", "name"], name="idx_member_genealogy_name"),
            models.Index(fields=["father"], name="idx_member_father"),
            models.Index(fields=["mother"], name="idx_member_mother"),
            models.Index(fields=["genealogy", "generation"], name="idx_member_gen_gen"),
        ]

    def clean(self):
        errors = {}
        if self.father_id and self.father_id == self.id:
            errors["father"] = "父亲不能是本人。"
        if self.mother_id and self.mother_id == self.id:
            errors["mother"] = "母亲不能是本人。"
        if self.father_id and self.mother_id and self.father_id == self.mother_id:
            errors["father"] = "父母不能是同一人。"
            errors["mother"] = "父母不能是同一人。"
        if self.generation is not None and self.generation < 1:
            errors["generation"] = "辈分必须大于等于1。"

        for field_name, parent in (("father", self.father), ("mother", self.mother)):
            if parent is None:
                continue
            if self.genealogy_id and parent.genealogy_id != self.genealogy_id:
                errors[field_name] = "父母必须属于同一族谱。"
            if self.birth_year and parent.birth_year and parent.birth_year >= self.birth_year:
                errors[field_name] = "父母出生年必须早于子女。"

        if self.birth_year and self.death_year and self.birth_year > self.death_year:
            errors["death_year"] = "去世年不能早于出生年。"

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        skip_validation = kwargs.pop("skip_validation", False)
        if not skip_validation:
            self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.id}-{self.name}"


class Marriage(models.Model):
    genealogy = models.ForeignKey(Genealogy, on_delete=models.CASCADE, related_name="marriages")
    spouse1 = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="marriages_as_spouse1")
    spouse2 = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="marriages_as_spouse2")
    marriage_year = models.IntegerField(null=True, blank=True)
    divorced_year = models.IntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(check=~Q(spouse1=F("spouse2")), name="ck_spouse_not_self"),
            models.CheckConstraint(
                check=Q(marriage_year__isnull=True)
                | Q(divorced_year__isnull=True)
                | Q(divorced_year__gte=F("marriage_year")),
                name="ck_marriage_year_order",
            ),
            models.UniqueConstraint(fields=["spouse1", "spouse2"], name="uq_marriage_pair"),
        ]
        indexes = [
            models.Index(fields=["spouse1"], name="idx_marriage_spouse1"),
            models.Index(fields=["spouse2"], name="idx_marriage_spouse2"),
        ]

    def clean(self):
        errors = {}
        if self.spouse1_id == self.spouse2_id:
            errors["spouse2"] = "配偶不能是同一人。"

        if self.spouse1 and self.spouse1.genealogy_id != self.genealogy_id:
            errors["spouse1"] = "配偶1必须属于当前族谱。"
        if self.spouse2 and self.spouse2.genealogy_id != self.genealogy_id:
            errors["spouse2"] = "配偶2必须属于当前族谱。"

        if self.marriage_year and self.divorced_year and self.divorced_year < self.marriage_year:
            errors["divorced_year"] = "离异年份不能早于结婚年份。"

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        skip_validation = kwargs.pop("skip_validation", False)

        if self.spouse1_id and self.spouse2_id and self.spouse1_id > self.spouse2_id:
            self.spouse1_id, self.spouse2_id = self.spouse2_id, self.spouse1_id

        if not skip_validation:
            self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.spouse1_id}<->{self.spouse2_id}"
