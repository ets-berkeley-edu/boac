<template>
  <div class="edit-note-comment">
    <RichTextEditor
      :id="`${idPrefix}-text`"
      :auto-focus="true"
      :disabled="isSaving"
      :enable-user-tags="true"
      :initial-value="commentText"
      :is-invalid="!!error"
      :label="`${comment ? 'Edit' : 'Add'} Comment`"
      :on-value-update="onInputText"
      :tagged-users="comment?.taggedUsers || {}"
      :user-tag-context="userTagContext"
      :invalid-user-tags="invalidUserTags"
      @update:invalid-user-tags="tags => invalidUserTags = tags"
    />
    <div aria-live="polite">
      <v-alert
        v-if="error"
        id="edit-comment-input-error"
        class="font-size-14 line-height-normal"
        density="compact"
        role="none"
        :text="error"
        type="error"
        variant="tonal"
      />
    </div>
    <AdvisingNoteAttachments
      :add="addCommentAttachments"
      :attachments="commentAttachments"
      class="attachments-edit py-3"
      :disabled="isSaving || isUpdatingAttachments"
      :id-prefix="idPrefix"
      :is-downloadable="!isSaving"
      :note="getComment()"
      :remove="removeAttachmentByIndex"
    />
    <div class="d-flex pt-2">
      <ProgressButton
        :id="`${idPrefix}-save-btn`"
        :action="onClickSave"
        :disabled="isSaving || isUpdatingAttachments || contextStore.currentUser.isAdmin || invalidUserTags.length > 0"
        class="mr-2"
        color="primary"
        :in-progress="isSaving"
        text="Save"
      />
      <v-btn
        :id="`${idPrefix}-cancel-btn`"
        color="primary"
        text="Cancel"
        variant="text"
        @click="onClickCancel"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import {clone, get, isEmpty, reject, trim} from 'lodash'
import {computed, onMounted, ref} from 'vue'
import type {InvalidUserTag, TagContext} from '@/lib/types'
import AdvisingNoteAttachments from '@/components/note/AdvisingNoteAttachments'
import ProgressButton from '@/components/util/ProgressButton'
import RichTextEditor from '@/components/util/RichTextEditor'
import {alertScreenReader} from '@/lib/utils'
import {getInvalidUserTagsFromError} from '@/lib/user-tags'
import {isExternalCommentParent} from '@/lib/comment'
import {useContextStore} from '@/stores/context'

const props = defineProps({
  cancel: {
    required: true,
    type: Function
  },
  comment: {
    default: undefined,
    required: false,
    type: Object
  },
  idPrefix: {
    required: true,
    type: String
  },
  parent: {
    required: true,
    type: Object
  },
  save: {
    required: true,
    type: Function
  }
})

const commentAttachments = ref([])
const commentText = ref('')
const contextStore = useContextStore()
const deleteAttachmentIds = ref([])
const error = ref()
// Tags the backend would reject. While this isn't empty, Save is disabled and the editor's warning says which tags to remove.
const invalidUserTags = ref<InvalidUserTag[]>([])
const isSaving = ref(false)
const isUpdatingAttachments = ref(false)

// Tells the tag autocomplete which note, appointment or eForm the comment belongs to, so only users who can see that
// parent are offered. External parents are identified by type and id; regular notes by their note id.
const userTagContext = computed<TagContext>(() => {
  const parent = props.parent
  return isExternalCommentParent(parent.type) ?
    {commentParentType: parent.parentType || parent.type, commentParentId: parent.id} :
    {parentNoteId: parent.id}
})

onMounted(() => {
  if (props.comment) {
    commentAttachments.value = clone(props.comment.attachments)
    commentText.value = props.comment.body
  }
})

const addCommentAttachments = attachments => {
  isUpdatingAttachments.value = true
  return new Promise(resolve => {
    commentAttachments.value = commentAttachments.value.concat(attachments)
    isUpdatingAttachments.value = false
    resolve()
  })
}

const getComment = () => {
  if (props.comment) {
    return props.comment
  }
  return {
    author: {
      uid: contextStore.currentUser.uid
    },
    parentNoteId: parent.id,
    peerAdvisingDepartmentId: parent.peerAdvisingDepartmentId
  }
}
const onClickCancel = () => {
  commentAttachments.value = []
  commentText.value = ''
  props.cancel()
}

const onClickSave = () => {
  const body = trim(commentText.value)
  if (isEmpty(body)) {
    error.value = 'Comment cannot be empty.'
  } else {
    const newAttachments = reject(commentAttachments.value, 'id')
    isSaving.value = true
    props.save(
      get(props.comment, 'id'),
      trim(commentText.value),
      newAttachments,
      deleteAttachmentIds.value
    ).then(() => isSaving.value = false).catch(saveError => {
      // Any other failure has already sent the user to the error page (axios-utils.ts). A save rejected for its tags
      // hasn't: show the server's list under the editor and keep the comment open.
      isSaving.value = false
      const invalidTags = getInvalidUserTagsFromError(saveError)
      if (invalidTags) {
        invalidUserTags.value = invalidTags
        alertScreenReader('Comment not saved. Remove the tags listed below the comment.')
      }
    })
  }
}

const onInputText = text => {
  commentText.value = text
  if (error.value) {
    error.value = null
  }
}

const removeAttachmentByIndex = index => {
  const attachment = commentAttachments.value[index]
  deleteAttachmentIds.value.push(attachment.id)
  commentAttachments.value.splice(index, 1)
  alertScreenReader(`Removed attachment '${attachment.displayName}'`)
}
</script>

<style scoped>
.edit-note-comment {
  width: calc(100% - 12rem);
}
</style>
