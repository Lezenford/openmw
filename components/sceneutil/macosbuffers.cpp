#include "macosbuffers.hpp"

#include <osg/DisplaySettings>
#include <osg/GLExtensions>
#include <osg/GraphicsContext>
#include <osg/State>

#include <algorithm>
#include <cstring>
#include <unordered_map>
#include <utility>
#include <vector>

namespace SceneUtil
{
    namespace
    {
        struct Buffer
        {
            GLsizeiptr mSize = 0;
            // The storage is filled up to this offset
            GLsizeiptr mWritten = 0;
            GLenum mUsage = 0;
            // Contents of the storage, empty until they are needed: most of the buffers are never rewritten
            std::vector<char> mCopy;
        };

        // It is cheaper to rewrite a part of a large buffer than to upload the whole of it
        constexpr GLsizeiptr sMaxCopySize = 1 << 20;

        // The engine has the only context, and all OpenGL calls are made by the thread which owns it
        std::unordered_map<GLuint, Buffer> sBuffers;
        // OSG updates arrays of the same buffer one after another in the order of offsets, only the first of them
        // needs a new storage
        GLuint sLastBuffer = 0;
        GLintptr sLastOffset = 0;

        decltype(osg::GLExtensions::glBufferData) sBufferData = nullptr;
        decltype(osg::GLExtensions::glBufferSubData) sBufferSubData = nullptr;
        decltype(osg::GLExtensions::glGetBufferSubData) sGetBufferSubData = nullptr;
        decltype(osg::GLExtensions::glDeleteBuffers) sDeleteBuffers = nullptr;

        GLuint getBoundBuffer(GLenum target)
        {
            GLint name = 0;
            if (target == GL_ARRAY_BUFFER_ARB)
                glGetIntegerv(GL_ARRAY_BUFFER_BINDING_ARB, &name);
            else if (target == GL_ELEMENT_ARRAY_BUFFER_ARB)
                glGetIntegerv(GL_ELEMENT_ARRAY_BUFFER_BINDING_ARB, &name);
            return static_cast<GLuint>(name);
        }

        void GL_APIENTRY bufferData(GLenum target, GLsizeiptr size, const GLvoid* data, GLenum usage)
        {
            sBufferData(target, size, data, usage);

            const GLuint name = getBoundBuffer(target);
            if (name == 0)
                return;
            Buffer& buffer = sBuffers[name];
            buffer = Buffer{ .mSize = size, .mWritten = data != nullptr ? size : 0, .mUsage = usage };
            if (usage != GL_STATIC_DRAW_ARB && size > 0 && size <= sMaxCopySize)
            {
                buffer.mCopy.resize(size);
                if (data != nullptr)
                    std::memcpy(buffer.mCopy.data(), data, size);
            }
            sLastBuffer = name;
            sLastOffset = -1;
        }

        void GL_APIENTRY bufferSubData(GLenum target, GLintptr offset, GLsizeiptr size, const GLvoid* data)
        {
            const GLuint name = getBoundBuffer(target);
            const auto found = sBuffers.find(name);
            if (found == sBuffers.end() || found->second.mSize > sMaxCopySize || offset < 0 || size <= 0
                || offset + size > found->second.mSize)
            {
                sBufferSubData(target, offset, size, data);
                return;
            }

            Buffer& buffer = found->second;
            const bool follows = name == sLastBuffer && offset > sLastOffset;
            sLastBuffer = name;
            sLastOffset = offset;

            if (follows || offset >= buffer.mWritten)
            {
                buffer.mWritten = std::max(buffer.mWritten, offset + size);
                if (!buffer.mCopy.empty())
                    std::memcpy(buffer.mCopy.data() + offset, data, size);
                sBufferSubData(target, offset, size, data);
                return;
            }

            if (buffer.mCopy.empty())
            {
                buffer.mCopy.resize(buffer.mSize);
                if (size != buffer.mSize)
                    sGetBufferSubData(target, 0, buffer.mSize, buffer.mCopy.data());
            }
            std::memcpy(buffer.mCopy.data() + offset, data, size);
            buffer.mWritten = buffer.mSize;
            sBufferData(target, buffer.mSize, buffer.mCopy.data(), buffer.mUsage);
        }

        void GL_APIENTRY deleteBuffers(GLsizei count, const GLuint* names)
        {
            for (GLsizei i = 0; i < count; ++i)
                sBuffers.erase(names[i]);
            sLastBuffer = 0;
            sDeleteBuffers(count, names);
        }
    }

    MacOSBuffersOperation::MacOSBuffersOperation()
        : GraphicsOperation("MacOSBuffersOperation", false)
    {
        // The hint is read when the viewer is realized, before the operation runs
        osg::DisplaySettings& settings = *osg::DisplaySettings::instance();
        if (settings.getVertexBufferHint() == osg::DisplaySettings::NO_PREFERENCE)
            settings.setVertexBufferHint(osg::DisplaySettings::VERTEX_BUFFER_OBJECT);
    }

    void MacOSBuffersOperation::operator()(osg::GraphicsContext* graphicsContext)
    {
        osg::GLExtensions& extensions = *graphicsContext->getState()->get<osg::GLExtensions>();
        if (extensions.glBufferData == bufferData || !extensions.glBufferData || !extensions.glBufferSubData
            || !extensions.glGetBufferSubData || !extensions.glDeleteBuffers)
            return;

        sBufferData = std::exchange(extensions.glBufferData, bufferData);
        sBufferSubData = std::exchange(extensions.glBufferSubData, bufferSubData);
        sGetBufferSubData = extensions.glGetBufferSubData;
        sDeleteBuffers = std::exchange(extensions.glDeleteBuffers, deleteBuffers);
    }
}
