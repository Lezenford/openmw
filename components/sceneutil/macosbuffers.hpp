#ifndef OPENMW_COMPONENTS_SCENEUTIL_MACOSBUFFERS_H
#define OPENMW_COMPONENTS_SCENEUTIL_MACOSBUFFERS_H

#include <osg/GraphicsThread>

#include <cstddef>

namespace SceneUtil
{
    /// Test build: works on every OS. Updating a vertex buffer gives it a new storage. The driver of macOS
    /// answers rewriting a part of a buffer which is still used for drawing by flushing all pending commands, and
    /// particles and animated meshes do it hundreds of times per frame.
    /// Has to be created before the viewer is realized.
    class MacOSBuffersOperation : public osg::GraphicsOperation
    {
    public:
        /// @param limit larger buffers are updated in the usual way, in bytes
        explicit MacOSBuffersOperation(std::ptrdiff_t limit);

        void operator()(osg::GraphicsContext* graphicsContext) override;
    };
}

#endif
